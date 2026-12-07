"""Módulo 3 · VIF, LightGBM con cinco particiones espaciales e inferencia (RF-006 a RF-008).

Cómo se evita la fuga de información entre entrenamiento y evaluación:

- La ciudad se divide en bloques cuadrados y cada bloque pertenece a una sola partición.
- Al evaluar una partición, no se entrena con sus bloques ni con una franja alrededor de ellos.
- El VIF de cada partición se calcula solo con celdas de la región de entrenamiento.
- Los hiperparámetros están fijados de antemano: no se ajustan con los datos de evaluación.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.errors import RasterioError
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject

from .common import ValidationFailure, issue
from .grid import GridSpec

FOLDS = 5
MIN_POSITIVE_CELLS = 20
SCL_WATER = 6
PREDICT_CHUNK = 50_000

# Valores conservadores para muestras pequeñas, fijados antes de evaluar.
ROUNDS = 200
PARAMS = {
    "objective": "binary",
    "learning_rate": 0.03,
    "num_leaves": 7,
    "max_depth": 3,
    "min_data_in_leaf": 10,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    # Mismo resultado en cada repetición (RNF-CAL-007).
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 1,
    "verbosity": -1,
}

# Perfiles de hiperparámetros. «standard» es el de los modelos 1 a 3; «regularized» tiene árboles más pequeños y
# más penalización: en la comparación declarada (docs/mejora-del-modelo.md, sección 11) dio +0,016 de AUC en
# 10 de 10 sorteos, sin llegar al umbral de mejora fijado de antemano.
PROFILES = {
    "standard": PARAMS,
    "regularized": PARAMS | {"num_leaves": 4, "max_depth": 2, "min_data_in_leaf": 20, "lambda_l2": 10.0},
}


@dataclass(frozen=True)
class Options:
    vif_threshold: float = 5.0
    block_size_m: float = 1000.0
    buffer_m: float = 250.0
    exclusion_m: float = 200.0
    negative_ratio: int = 1
    repetitions: int = 10
    seed: int = 42
    profile: str = "standard"


# -- Agua ---------------------------------------------------------------------
def water_from_polygons(spec: GridSpec, geometries) -> np.ndarray:
    """Celdas cuyo centro cae dentro de un polígono de agua. Las líneas no delimitan superficie."""
    polygons = [g for g in geometries if g is not None and not g.is_empty and shapely.get_dimensions(g) == 2]
    if not polygons:
        return np.zeros(spec.shape, dtype=bool)
    return rasterize(
        [(g, 1) for g in polygons], out_shape=spec.shape, transform=spec.transform, fill=0, dtype="uint8"
    ).astype(bool)


def water_from_raster(path: Path, spec: GridSpec) -> tuple[np.ndarray, dict, float]:
    """Agua a partir de una capa SCL de Sentinel-2 (clase 6) o de una máscara binaria (1).

    Devuelve (máscara, regla aplicada, fracción de la cuadrícula que el archivo no cubre).
    """
    try:
        with rasterio.open(path, driver="GTiff") as src:
            data = src.read(1)
            transform, crs = src.transform, src.crs
    except RasterioError as exc:
        raise ValidationFailure("unreadable", "No se pudo leer la máscara de agua.") from exc
    present = np.unique(data)
    if not np.issubdtype(data.dtype, np.integer) or present.min() < 0 or present.max() > 11:
        raise ValidationFailure(
            "water_mask_values", "La máscara de agua debe ser la capa SCL de Sentinel-2 (clases 0 a 11) o binaria."
        )
    if present.max() <= 1:
        value, rule = 1, "máscara binaria: agua = 1"
    else:
        value, rule = SCL_WATER, "clasificación de escena (SCL) de Sentinel-2: agua = clase 6"
    warped = np.full(spec.shape, 255, dtype="uint8")
    reproject(
        data.astype("uint8"),
        warped,
        src_transform=transform,
        src_crs=crs,
        src_nodata=None,
        dst_transform=spec.transform,
        dst_crs=spec.crs,
        dst_nodata=255,
        resampling=Resampling.nearest,
    )
    return warped == value, {"rule": rule, "water_value": value}, float((warped == 255).mean())


# -- Muestras -----------------------------------------------------------------
def cell_xy(spec: GridSpec, rows: np.ndarray, columns: np.ndarray):
    return (
        spec.xmin + (columns + 0.5) * spec.resolution_m,
        spec.ymax - (rows + 0.5) * spec.resolution_m,
    )


def positive_cells(spec: GridSpec, valid: np.ndarray, water: np.ndarray, geometries) -> tuple[np.ndarray, dict]:
    """Celdas con algún registro de inundación. Varios registros en una celda cuentan una vez."""
    marked = np.zeros(spec.shape, dtype=bool)
    counts = {"records": 0, "used": 0, "on_water": 0, "outside_valid_area": 0}
    for geometry in geometries:
        if geometry is None or geometry.is_empty:
            continue
        counts["records"] += 1
        cells = np.zeros(spec.shape, dtype=bool)
        if shapely.get_dimensions(geometry) == 2:
            cells = rasterize(
                [(geometry, 1)], out_shape=spec.shape, transform=spec.transform, fill=0, dtype="uint8"
            ).astype(bool)
        if not cells.any():
            # Puntos, y polígonos tan pequeños que no cubren el centro de ninguna celda.
            parts = shapely.get_parts(geometry)
            if shapely.get_dimensions(geometry) == 2:
                parts = [geometry.representative_point()]
            for point in parts:
                column = int(np.floor((point.x - spec.xmin) / spec.resolution_m))
                row = int(np.floor((spec.ymax - point.y) / spec.resolution_m))
                if 0 <= row < spec.height and 0 <= column < spec.width:
                    cells[row, column] = True
        if (cells & valid).any():
            counts["used"] += 1
            marked |= cells & valid
        elif (cells & water).any():
            counts["on_water"] += 1
        else:
            counts["outside_valid_area"] += 1
    return marked, counts


def distance_to_records(x: np.ndarray, y: np.ndarray, geometries) -> np.ndarray:
    """Distancia de cada celda al registro de inundación más cercano, esté dentro o fuera del perímetro."""
    items = np.asarray([g for g in geometries if g is not None and not g.is_empty], dtype=object)
    tree = shapely.STRtree(items)
    result = np.empty(x.size)
    for start in range(0, x.size, PREDICT_CHUNK):
        points = shapely.points(x[start : start + PREDICT_CHUNK], y[start : start + PREDICT_CHUNK])
        index, distance = tree.query_nearest(points, return_distance=True, all_matches=False)
        result[start + index[0]] = distance
    return result


# -- Bloques y particiones ----------------------------------------------------
def spatial_blocks(x: np.ndarray, y: np.ndarray, size_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (índice de bloque de cada celda, esquinas suroeste de cada bloque en múltiplos del tamaño)."""
    keys = np.column_stack([np.floor(x / size_m), np.floor(y / size_m)]).astype("int64")
    blocks, index = np.unique(keys, axis=0, return_inverse=True)
    return index.reshape(-1), blocks


def assign_folds(positives: np.ndarray, cells: np.ndarray, seed: int, folds: int = FOLDS) -> np.ndarray:
    """Reparte bloques enteros equilibrando primero los registros y después la superficie."""
    if int((positives > 0).sum()) < folds:
        raise ValidationFailure(
            "insufficient_blocks",
            f"Solo hay registros en {int((positives > 0).sum())} bloques; se necesitan al menos {folds}. "
            "Usa bloques más pequeños.",
        )
    tie = np.random.default_rng(seed).random(positives.size)
    order = np.lexsort((tie, -cells, -positives))
    load = np.zeros((folds, 2))
    result = np.empty(positives.size, dtype="int64")
    for block in order:
        if positives[block]:
            chosen = min(range(folds), key=lambda f: (load[f, 0], load[f, 1]))
        else:
            chosen = int(np.argmin(load[:, 1]))
        result[block] = chosen
        load[chosen] += (positives[block], cells[block])
    return result


def outside_buffer(x: np.ndarray, y: np.ndarray, blocks: np.ndarray, size_m: float, buffer_m: float) -> np.ndarray:
    """Verdadero para los puntos que no están en esos bloques ni a `buffer_m` o menos de ellos."""
    keep = np.ones(x.size, dtype=bool)
    for column, row in blocks:
        dx = np.maximum(np.maximum(column * size_m - x, x - (column + 1) * size_m), 0)
        dy = np.maximum(np.maximum(row * size_m - y, y - (row + 1) * size_m), 0)
        keep &= np.hypot(dx, dy) > buffer_m
    return keep


# -- Multicolinealidad (RF-006) -----------------------------------------------
def variance_inflation(matrix: np.ndarray) -> np.ndarray:
    """VIF de cada columna: 1 / (1 − R²) de su regresión sobre las demás. Infinito si es combinación exacta."""
    spread = matrix.std(axis=0)
    if (spread == 0).any():
        raise ValueError("Hay columnas constantes")
    z = (matrix - matrix.mean(axis=0)) / spread
    gram = z.T @ z / len(z)
    result = np.ones(z.shape[1])
    if z.shape[1] == 1:
        return result
    for j in range(z.shape[1]):
        others = np.delete(np.arange(z.shape[1]), j)
        coefficients = np.linalg.lstsq(gram[np.ix_(others, others)], gram[others, j], rcond=None)[0]
        residual = 1.0 - float(gram[others, j] @ coefficients)
        result[j] = 1.0 / residual if residual > 1e-10 else np.inf
    return result


def select_variables(matrix: np.ndarray, codes: list[str], threshold: float) -> tuple[list[str], dict]:
    """Retira de una en una la variable con mayor VIF hasta que ninguna supere el umbral.

    Devuelve (variables conservadas, informe por variable: incluida, VIF y motivo).
    """
    report: dict = {}
    spread = matrix.std(axis=0)
    kept = []
    for position, code in enumerate(codes):
        if spread[position] == 0:
            report[code] = {"included": False, "vif": None, "reason": "constant"}
        else:
            kept.append(code)
    while True:
        if not kept:
            raise ValidationFailure("no_variables", "Ninguna variable aporta información: todas son constantes.")
        values = variance_inflation(matrix[:, [codes.index(c) for c in kept]])
        worst = int(np.argmax(values))
        if values[worst] <= threshold:
            break
        value = float(values[worst])
        report[kept.pop(worst)] = {
            "included": False,
            "vif": round(value, 4) if np.isfinite(value) else None,
            "reason": "collinear",
        }
    for code, value in zip(kept, values, strict=True):
        report[code] = {"included": True, "vif": round(float(value), 4), "reason": None}
    return kept, report


# -- Métricas -----------------------------------------------------------------
def auc_roc(labels: np.ndarray, scores: np.ndarray) -> float:
    """Área bajo la curva ROC (estadístico de Mann-Whitney, con empates a medias)."""
    positives = int(labels.sum())
    negatives = labels.size - positives
    if not positives or not negatives:
        raise ValueError("El AUC necesita las dos clases")
    _, inverse, counts = np.unique(scores, return_inverse=True, return_counts=True)
    average_rank = np.cumsum(counts) - (counts - 1) / 2.0
    ranks = average_rank[inverse.reshape(-1)]
    return float((ranks[labels == 1].sum() - positives * (positives + 1) / 2) / (positives * negatives))


def brier(labels: np.ndarray, scores: np.ndarray) -> float:
    return float(np.mean((scores - labels) ** 2))


def population_brier(labels: np.ndarray, scores: np.ndarray, candidates: int) -> dict:
    """Brier a la prevalencia de la población evaluada (métrica adicional; no decide la aceptación).

    La muestra tiene una celda no inundada por cada inundada (o las que fije `negative_ratio`), así que la
    probabilidad del modelo está en esa escala. Se corrige con el cambio de prevalencia (se suma al logit
    log(π/(1-π)) - log(s/(1-s))) y cada celda no inundada pesa lo que representa de las `candidates` celdas
    posibles. Con prevalencias muy bajas el Brier cae casi a cero **aunque el modelo no sepa nada**: por eso se
    informa junto con su referencia (π(1-π)) y la habilidad 1 - Brier/referencia, que vale 0 sin información y
    1 con predicción perfecta.
    """
    positives = float(labels.sum())
    negatives = float((labels == 0).sum())
    sample = positives / (positives + negatives)
    prevalence = positives / (positives + candidates)
    clipped = np.clip(scores, 1e-9, 1 - 1e-9)
    shift = np.log(prevalence / (1 - prevalence)) - np.log(sample / (1 - sample))
    adjusted = 1 / (1 + np.exp(-(np.log(clipped / (1 - clipped)) + shift)))
    weights = np.where(labels == 1, 1.0, candidates / negatives)
    value = float(np.sum(weights * (adjusted - labels) ** 2) / np.sum(weights))
    reference = prevalence * (1 - prevalence)
    return {"prevalence": prevalence, "brier": value, "reference": reference, "skill": 1 - value / reference}


def _spread(values: list[float]) -> dict:
    data = np.asarray(values)
    return {
        "mean": round(float(data.mean()), 4),
        "std": round(float(data.std()), 4),
        "min": round(float(data.min()), 4),
        "max": round(float(data.max()), 4),
    }


# -- Entrenamiento (RF-007) ---------------------------------------------------
def _train(matrix: np.ndarray, labels: np.ndarray, names: list[str], seed: int, profile: str = "standard"):
    import lightgbm as lgb

    data = lgb.Dataset(matrix, label=labels, feature_name=names, free_raw_data=True)
    return lgb.train(PROFILES[profile] | {"seed": seed}, data, num_boost_round=ROUNDS)


def _predict(booster, matrix: np.ndarray) -> np.ndarray:
    return booster.predict(matrix, num_threads=1)


def train_susceptibility(
    spec: GridSpec,
    stack: dict[str, np.ndarray],
    valid: np.ndarray,
    water: np.ndarray,
    records,
    options: Options,
    progress: Callable[[str], None] = lambda _: None,
) -> dict:
    """Valida con particiones espaciales, entrena el modelo final y calcula la probabilidad por celda.

    `stack`: variables sobre la cuadrícula; `valid`: celdas con todas ellas y sin agua.
    """
    codes = list(stack)
    positive_mask, counts = positive_cells(spec, valid, water, records)
    rows, columns = np.nonzero(valid)
    x, y = cell_xy(spec, rows, columns)
    features = np.column_stack([stack[c][rows, columns] for c in codes]).astype("float64")
    positive = np.flatnonzero(positive_mask[rows, columns])
    if positive.size < MIN_POSITIVE_CELLS:
        raise ValidationFailure(
            "insufficient_records",
            f"Hay {positive.size} celdas con registros dentro del área válida; se necesitan al menos "
            f"{MIN_POSITIVE_CELLS}.",
        )
    candidates = np.flatnonzero(distance_to_records(x, y, records) > options.exclusion_m)
    block_of, blocks = spatial_blocks(x, y, options.block_size_m)
    block_positives = np.bincount(block_of[positive], minlength=len(blocks))
    block_fold = assign_folds(block_positives, np.bincount(block_of, minlength=len(blocks)), options.seed)
    fold_of = block_fold[block_of]

    # Región de entrenamiento de cada partición y variables que el VIF conserva en ella.
    regions, fold_variables = [], []
    for fold in range(FOLDS):
        region = outside_buffer(x, y, blocks[block_fold == fold], options.block_size_m, options.buffer_m)
        regions.append(region)
        fold_variables.append(select_variables(features[region], codes, options.vif_threshold)[0])

    # Celdas no inundadas: en cada partición, `negative_ratio` por cada celda positiva.
    draws = []
    for draw in range(options.repetitions):
        rng = np.random.default_rng([options.seed, draw])
        chosen = []
        for fold in range(FOLDS):
            wanted = int((fold_of[positive] == fold).sum()) * options.negative_ratio
            pool = candidates[fold_of[candidates] == fold]
            if pool.size < wanted:
                raise ValidationFailure(
                    "insufficient_negatives",
                    "No quedan suficientes celdas alejadas de los registros. Reduce la distancia de exclusión.",
                )
            chosen.append(rng.choice(pool, size=wanted, replace=False))
        draws.append(np.sort(np.concatenate(chosen)))

    metrics, pooled = [], {"auc": [], "brier": [], "population": []}
    for draw, negative in enumerate(draws):
        sample = np.concatenate([positive, negative])
        labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
        scores = np.full(sample.size, np.nan)
        for fold in range(FOLDS):
            test = fold_of[sample] == fold
            train = regions[fold][sample] & ~test
            names = fold_variables[fold]
            use = [codes.index(c) for c in names]
            if len(np.unique(labels[train])) < 2:
                raise ValidationFailure(
                    "insufficient_training",
                    "Una partición se queda sin ejemplos para entrenar. Reduce la franja de separación.",
                )
            booster = _train(
                features[np.ix_(sample[train], use)],
                labels[train],
                names,
                options.seed + draw * 10 + fold,
                options.profile,
            )
            scores[test] = _predict(booster, features[np.ix_(sample[test], use)])
            metrics.append(
                {
                    "scope": "fold",
                    "draw": draw,
                    "fold": fold,
                    "auc": round(auc_roc(labels[test], scores[test]), 4),
                    "brier": round(brier(labels[test], scores[test]), 4),
                    "test_positives": int(labels[test].sum()),
                    "test_negatives": int((labels[test] == 0).sum()),
                    "train_positives": int(labels[train].sum()),
                    "train_negatives": int((labels[train] == 0).sum()),
                    "variables": names,
                }
            )
        pooled["auc"].append(auc_roc(labels, scores))
        pooled["brier"].append(brier(labels, scores))
        pooled["population"].append(population_brier(labels, scores, int(candidates.size)))
        metrics.append(
            {
                "scope": "pooled",
                "draw": draw,
                "fold": None,
                "auc": round(pooled["auc"][-1], 4),
                "brier": round(pooled["brier"][-1], 4),
                "test_positives": int(positive.size),
                "test_negatives": int(negative.size),
                "train_positives": None,
                "train_negatives": None,
                "variables": [],
            }
        )
        progress(f"validación espacial: sorteo {draw + 1} de {options.repetitions}")

    # Modelo final: un modelo por sorteo, con todos los registros; la probabilidad es su promedio.
    final_names, report = select_variables(features, codes, options.vif_threshold)
    for code in codes:
        report[code]["excluded_in_folds"] = sum(code not in names for names in fold_variables)
    use = [codes.index(c) for c in final_names]
    everything = features[:, use]
    total = np.zeros(rows.size)
    models = []
    for draw, negative in enumerate(draws):
        sample = np.concatenate([positive, negative])
        labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
        booster = _train(everything[sample], labels, final_names, options.seed + draw, options.profile)
        for start in range(0, rows.size, PREDICT_CHUNK):
            total[start : start + PREDICT_CHUNK] += _predict(booster, everything[start : start + PREDICT_CHUNK])
        models.append(booster.model_to_string())
        progress(f"modelo final: {draw + 1} de {options.repetitions}")
    probability = np.full(spec.shape, -9999.0, dtype="float32")
    probability[rows, columns] = np.clip(total / len(draws), 0.0, 1.0)

    folds = []
    for fold in range(FOLDS):
        own = [m for m in metrics if m["fold"] == fold]
        folds.append(
            {
                "fold": fold,
                "blocks": int((block_fold == fold).sum()),
                "positives": own[0]["test_positives"],
                "train_positives": own[0]["train_positives"],
                "auc": _spread([m["auc"] for m in own]),
                "brier": _spread([m["brier"] for m in own]),
            }
        )

    def sample_rows():
        """Conjunto de entrenamiento: positivas (todas las repeticiones) y negativas de cada sorteo."""
        groups = [(None, 1, positive)] + [(d, 0, negative) for d, negative in enumerate(draws)]
        for draw, label, cells in groups:
            for cell in cells:
                yield [
                    int(rows[cell]),
                    int(columns[cell]),
                    float(x[cell]),
                    float(y[cell]),
                    int(block_of[cell]),
                    int(fold_of[cell]),
                    "" if draw is None else draw,
                    label,
                    *[float(v) for v in features[cell]],
                ]

    return {
        "probability": probability,
        "models": models,
        "variables": final_names,
        "variable_report": report,
        "metrics": metrics,
        "dataset_header": ["fila", "columna", "x", "y", "bloque", "particion", "sorteo", "inundada", *codes],
        "dataset_rows": sample_rows(),
        "summary": {
            "records": counts,
            "positive_cells": int(positive.size),
            "negative_cells_per_draw": int(draws[0].size),
            "candidate_negative_cells": int(candidates.size),
            "valid_cells": int(rows.size),
            "blocks": len(blocks),
            "blocks_with_records": int((block_positives > 0).sum()),
            "folds": folds,
            "auc": _spread(pooled["auc"]),
            "brier": _spread(pooled["brier"]),
            "population_brier": {
                "prevalence": round(pooled["population"][0]["prevalence"], 8),
                "brier": _spread([p["brier"] for p in pooled["population"]]),
                "reference": round(pooled["population"][0]["reference"], 8),
                "skill": _spread([p["skill"] for p in pooled["population"]]),
            },
            "profile": options.profile,
            "hyperparameters": PROFILES[options.profile] | {"rounds": ROUNDS},
            # Brier de quien predice siempre la proporción de positivas: referencia sin información.
            "brier_baseline": round(1 / (1 + options.negative_ratio) * (1 - 1 / (1 + options.negative_ratio)), 4),
        },
    }


def acceptance(summary: dict, min_auc: float = 0.92, max_brier: float = 0.10) -> tuple[dict, list]:
    """RNF-CAL-002: meta de discriminación y error en bloques independientes."""
    met = summary["auc"]["mean"] >= min_auc and summary["brier"]["mean"] <= max_brier
    target = {"min_auc": min_auc, "max_brier": max_brier, "met": bool(met)}
    if met:
        return target, []
    return target, [
        issue(
            "target_not_met",
            f"AUC-ROC {summary['auc']['mean']:.3f} y Brier {summary['brier']['mean']:.3f}: no cumple la meta de la ERS "
            f"(AUC ≥ {min_auc:.2f} y Brier ≤ {max_brier:.2f}). El modelo no se acepta.",
        )
    ]
