"""Análisis declarado: los algoritmos y variables del artículo (docs/mejora-del-modelo.md, sección 13).

Repite la validación del modelo 3 (mismas celdas, particiones, franja, sorteos y VIF) con cinco algoritmos y
dos conjuntos de variables. Los hiperparámetros se eligen dentro de cada entrenamiento (búsqueda anidada).
No escribe en la base ni sustituye a ningún modelo. Antes hay que ejecutar `variables_articulo.py`.

    python scripts/analisis/herramientas_articulo.py [carpeta con xgboost]

SVM y MLP están escritos con NumPy y SciPy porque el equipo donde se ejecutó bloquea scikit-learn.
"""

import json
import sys
from itertools import product
from pathlib import Path

import numpy as np
import rasterio
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
if len(sys.argv) > 1:
    sys.path.append(sys.argv[1])

import lightgbm as lgb
import xgboost as xgb
from algoritmos import CODES, DATA, MODEL_DIR, load
from app.geo import modeling

EXTRA = ["orient_sen", "orient_cos", "curv_plana", "curv_perfil", "dist_costa", "ndwi"]
REFERENCE_AUC, REFERENCE_BRIER = 0.7723, 0.2003
MINIMUM_GAIN, MINIMUM_DRAWS = 0.03, 8


# -- Algoritmos: cada uno recibe (X, y, ajustes, semilla) y devuelve una función que da probabilidades -----------
def lightgbm_fit(x, y, settings, seed):
    params = modeling.PARAMS | settings | {"seed": seed}
    booster = lgb.train(params, lgb.Dataset(x, label=y), num_boost_round=modeling.ROUNDS)
    return lambda m: booster.predict(m, num_threads=1)


def forest_fit(x, y, settings, seed):
    extra = {
        "boosting": "rf",
        "bagging_fraction": 0.632,
        "bagging_freq": 1,
        "max_depth": -1,
        "lambda_l2": 0.0,
    }
    return lightgbm_fit(x, y, extra | settings, seed)


def xgboost_fit(x, y, settings, seed):
    params = {
        "objective": "binary:logistic",
        "eta": 0.03,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
    }
    params |= {"seed": seed, "nthread": 1, "verbosity": 0} | settings
    booster = xgb.train(params, xgb.DMatrix(x, label=y), num_boost_round=modeling.ROUNDS)
    return lambda m: booster.predict(xgb.DMatrix(m))


def _scaler(x):
    mean, std = x.mean(axis=0), x.std(axis=0)
    std[std == 0] = 1.0
    return lambda m: (m - mean) / std


def _sigmoid(t):
    return 1 / (1 + np.exp(-np.clip(t, -35, 35)))


def _svm_machine(z, y, c, gamma):
    """SVM de núcleo gaussiano resuelta en el dual; el sesgo entra sumando 1 al núcleo."""
    sign = 2.0 * y - 1

    def kernel(a):
        squared = (a**2).sum(1)[:, None] + (z**2).sum(1)[None, :] - 2 * a @ z.T
        return np.exp(-gamma * np.maximum(squared, 0)) + 1.0

    q = np.outer(sign, sign) * kernel(z)

    def dual(alpha):
        product_ = q @ alpha
        return 0.5 * alpha @ product_ - alpha.sum(), product_ - 1

    solution = minimize(
        dual,
        np.zeros(len(y)),
        jac=True,
        method="L-BFGS-B",
        bounds=[(0, c)] * len(y),
        options={"maxiter": 400},
    )
    weights = solution.x * sign
    return lambda a: kernel(a) @ weights


def svm_fit(x, y, settings, seed):
    scale = _scaler(x)
    z = scale(x)
    # Probabilidades con la sigmoide de Platt, ajustada sobre decisiones de tres cortes internos.
    order = np.random.default_rng(seed).permutation(len(y))
    held = np.zeros(len(y))
    for part in np.array_split(order, 3):
        rest = np.setdiff1d(order, part)
        held[part] = _svm_machine(z[rest], y[rest], **settings)(z[part])

    def loss(w):
        p = _sigmoid(w[0] * held + w[1])
        value = -np.sum(y * np.log(p + 1e-12) + (1 - y) * np.log(1 - p + 1e-12))
        return value, np.array([np.sum((p - y) * held), np.sum(p - y)])

    a, b = minimize(loss, np.array([1.0, 0.0]), jac=True, method="L-BFGS-B").x
    machine = _svm_machine(z, y, **settings)
    return lambda m: _sigmoid(a * machine(scale(m)) + b)


def mlp_fit(x, y, settings, seed, epochs=150, batch=32, dropout=0.2):
    """Perceptrón de tres capas ocultas con ReLU, abandono y Adam."""
    scale = _scaler(x)
    z = scale(x)
    rng = np.random.default_rng(seed)
    sizes = [z.shape[1], *settings["layers"], 1]
    weights = [rng.normal(0, np.sqrt(2 / i), (i, o)) for i, o in zip(sizes[:-1], sizes[1:], strict=True)]
    biases = [np.zeros(o) for o in sizes[1:]]
    parameters = weights + biases
    first = [np.zeros_like(p) for p in parameters]
    second = [np.zeros_like(p) for p in parameters]
    step = 0
    for _ in range(epochs):
        order = rng.permutation(len(y))
        for start in range(0, len(y), batch):
            index = order[start : start + batch]
            activations, masks = [z[index]], []
            for layer in range(3):
                out = np.maximum(activations[-1] @ weights[layer] + biases[layer], 0)
                mask = (rng.random(out.shape) > dropout) / (1 - dropout)
                masks.append(mask)
                activations.append(out * mask)
            p = _sigmoid(activations[-1] @ weights[3] + biases[3])
            delta = (p - y[index, None]) / len(index)
            grad_w, grad_b = [None] * 4, [None] * 4
            for layer in range(3, -1, -1):
                grad_w[layer] = activations[layer].T @ delta + settings["decay"] * weights[layer]
                grad_b[layer] = delta.sum(axis=0)
                if layer:
                    delta = (delta @ weights[layer].T) * masks[layer - 1] * (activations[layer] > 0)
            step += 1
            for k, grad in enumerate(grad_w + grad_b):
                first[k] = 0.9 * first[k] + 0.1 * grad
                second[k] = 0.999 * second[k] + 0.001 * grad**2
                corrected = first[k] / (1 - 0.9**step)
                parameters[k] -= settings["rate"] * corrected / (np.sqrt(second[k] / (1 - 0.999**step)) + 1e-8)

    def predict(m):
        out = scale(m)
        for layer in range(3):
            out = np.maximum(out @ weights[layer] + biases[layer], 0)
        return _sigmoid(out @ weights[3] + biases[3]).ravel()

    return predict


def grid_of(**options):
    return [dict(zip(options, values, strict=True)) for values in product(*options.values())]


# Doce combinaciones por algoritmo, fijadas antes de ejecutar.
ALGORITHMS = {
    "Random Forest": (
        forest_fit,
        grid_of(
            num_leaves=[7, 15, 31],
            min_data_in_leaf=[5, 10],
            feature_fraction=[0.3, 0.7],
        ),
    ),
    "XGBoost": (
        xgboost_fit,
        grid_of(max_depth=[2, 3, 4], min_child_weight=[1, 5], reg_lambda=[1.0, 10.0]),
    ),
    "LightGBM": (
        lightgbm_fit,
        [
            {
                "num_leaves": leaves,
                "max_depth": depth,
                "min_data_in_leaf": data,
                "lambda_l2": l2,
            }
            for (leaves, depth), data, l2 in product([(4, 2), (7, 3), (15, 4)], [10, 20], [1.0, 10.0])
        ],
    ),
    "SVM-RBF": (svm_fit, grid_of(c=[0.1, 1.0, 10.0, 100.0], gamma=[0.03, 0.1, 0.3])),
    "MLP": (
        mlp_fit,
        grid_of(
            layers=[(16, 16, 16), (32, 32, 32), (64, 32, 16)],
            decay=[1e-4, 1e-2],
            rate=[1e-3, 1e-2],
        ),
    ),
}


# -- Medidas ---------------------------------------------------------------------------------------------------
def measures(labels, scores) -> dict:
    order = np.argsort(-scores, kind="stable")
    hits = labels[order]
    precision = np.cumsum(hits) / np.arange(1, len(hits) + 1)
    predicted = scores >= 0.5
    tp = float((predicted & (labels == 1)).sum())
    fp = float((predicted & (labels == 0)).sum())
    fn = float((~predicted & (labels == 1)).sum())
    tn = float((~predicted & (labels == 0)).sum())
    total = tp + fp + fn + tn
    observed = (tp + tn) / total
    chance = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / total**2
    return {
        "auc": modeling.auc_roc(labels, scores),
        "brier": modeling.brier(labels, scores),
        "auc_pr": float(np.sum(precision * hits) / hits.sum()),
        "f1": 2 * tp / (2 * tp + fp + fn) if tp else 0.0,
        "kappa": (observed - chance) / (1 - chance) if chance < 1 else 0.0,
    }


# -- Protocolo del modelo 3 --------------------------------------------------------------------------------------
def protocol():
    spec, stack, valid, records = load()
    for code in EXTRA:
        with rasterio.open(MODEL_DIR / "variables_articulo" / f"{code}.tif") as src:
            values = src.read(1).astype("float64")
            values[values == src.nodata] = np.nan
            stack[code] = values
    if any(not np.isfinite(stack[c][valid]).all() for c in EXTRA):
        raise SystemExit("Las variables nuevas no cubren las celdas del modelo: la comparación no sería emparejada.")
    options = modeling.Options()
    codes = CODES + EXTRA
    positive_mask, _ = modeling.positive_cells(spec, valid, np.zeros(spec.shape, dtype=bool), records)
    rows, columns = np.nonzero(valid)
    x, y = modeling.cell_xy(spec, rows, columns)
    features = np.column_stack([stack[c][rows, columns] for c in codes]).astype("float64")
    positive = np.flatnonzero(positive_mask[rows, columns])
    candidates = np.flatnonzero(modeling.distance_to_records(x, y, records) > options.exclusion_m)
    block_of, blocks = modeling.spatial_blocks(x, y, options.block_size_m)
    counts = np.bincount(block_of[positive], minlength=len(blocks))
    block_fold = modeling.assign_folds(counts, np.bincount(block_of, minlength=len(blocks)), options.seed)
    fold_of = block_fold[block_of]
    regions = [
        modeling.outside_buffer(x, y, blocks[block_fold == f], options.block_size_m, options.buffer_m)
        for f in range(modeling.FOLDS)
    ]
    draws = []
    for draw in range(options.repetitions):
        rng = np.random.default_rng([options.seed, draw])
        chosen = []
        for fold in range(modeling.FOLDS):
            wanted = int((fold_of[positive] == fold).sum()) * options.negative_ratio
            chosen.append(rng.choice(candidates[fold_of[candidates] == fold], size=wanted, replace=False))
        draws.append(np.sort(np.concatenate(chosen)))
    selected = {}
    for name, used in (("A", CODES), ("B", codes)):
        use = [codes.index(c) for c in used]
        selected[name] = []
        for fold in range(modeling.FOLDS):
            kept = modeling.select_variables(features[np.ix_(regions[fold], use)], list(used), options.vif_threshold)[0]
            selected[name].append([codes.index(c) for c in kept])
    return features, codes, positive, draws, regions, fold_of, selected, options


def tune(fit, grid, x, y, groups, seed):
    """Elige los ajustes por el AUC en las particiones interiores (las que no se están evaluando)."""
    best, best_auc = grid[0], -1.0
    for settings in grid:
        scores = np.zeros(len(y))
        for group in np.unique(groups):
            test = groups == group
            scores[test] = fit(x[~test], y[~test], settings, seed)(x[test])
        value = modeling.auc_roc(y, scores)
        if value > best_auc:
            best, best_auc = settings, value
    return best


def evaluate(data, fit, grid, variables):
    features, _, positive, draws, regions, fold_of, selected, options = data
    results = []
    for draw, negative in enumerate(draws):
        sample = np.concatenate([positive, negative])
        labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
        scores = np.full(sample.size, np.nan)
        for fold in range(modeling.FOLDS):
            test = fold_of[sample] == fold
            train = regions[fold][sample] & ~test
            use = selected[variables][fold]
            x, y = features[np.ix_(sample[train], use)], labels[train]
            seed = options.seed + draw * 10 + fold
            settings = tune(fit, grid, x, y, fold_of[sample[train]], seed) if len(grid) > 1 else grid[0]
            scores[test] = fit(x, y, settings, seed)(features[np.ix_(sample[test], use)])
        results.append(measures(labels, scores))
    return results


def summary(results) -> dict:
    return {k: float(np.mean([r[k] for r in results])) for k in results[0]}


def main() -> None:
    data = protocol()
    codes, selected = data[1], data[6]
    reference = evaluate(data, lightgbm_fit, [{}], "A")
    base = summary(reference)
    print(
        f"Referencia (modelo 3): AUC {base['auc']:.4f} · Brier {base['brier']:.4f} · AUC-PR {base['auc_pr']:.3f} "
        f"· F1 {base['f1']:.3f} · Kappa {base['kappa']:.3f}",
        flush=True,
    )
    if abs(base["auc"] - REFERENCE_AUC) > 5e-4 or abs(base["brier"] - REFERENCE_BRIER) > 5e-4:
        raise SystemExit("La referencia no reproduce el modelo 3: la comparación no sería válida.")
    dropped = sorted({codes[i] for i in range(len(codes))} - {codes[i] for fold in selected["B"] for i in fold})
    print(
        "Variables del conjunto B que el VIF excluye en todas las particiones:",
        dropped,
        flush=True,
    )
    report = {"referencia": base}
    for variables in ("A", "B"):
        for name, (fit, grid) in ALGORITHMS.items():
            results = evaluate(data, fit, grid, variables)
            s = summary(results)
            difference = np.array([a["auc"] - b["auc"] for a, b in zip(results, reference, strict=True)])
            wins = int((difference > 0).sum())
            met = bool(difference.mean() > MINIMUM_GAIN and wins >= MINIMUM_DRAWS)
            print(
                f"{variables} {name}: AUC {s['auc']:.4f} · Brier {s['brier']:.4f} · AUC-PR {s['auc_pr']:.3f} · "
                f"F1 {s['f1']:.3f} · Kappa {s['kappa']:.3f} · diferencia {difference.mean():+.4f} · "
                f"{wins}/10 · {'SE CUMPLE' if met else 'no cumple'}",
                flush=True,
            )
            report[f"{variables} {name}"] = s | {
                "diferencia": float(difference.mean()),
                "ganados": wins,
                "cumple": met,
            }
    out = DATA / "analisis_herramientas_2026-12-09"
    out.mkdir(parents=True, exist_ok=True)
    (out / "resultado.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
