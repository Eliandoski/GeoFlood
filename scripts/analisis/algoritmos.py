"""Análisis declarado: ¿mejora el modelo con otro algoritmo? (docs/mejora-del-modelo.md, sección 11).

Usa los archivos locales de `datos/` y el mismo código de entrenamiento que el servidor; solo cambia el
algoritmo de cada partición. No escribe en la base ni sustituye a ningún modelo. Desde la raíz:

    python scripts/analisis/algoritmos.py
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import rasterio
from scipy.optimize import minimize

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from app.geo import modeling
from app.geo.grid import GridSpec

DATA = REPO / "datos"
MODEL_DIR = DATA / "pugs_2026-12-02"
CODES = [
    "elevacion",
    "pendiente",
    "twi",
    "spi",
    "ndvi",
    "ndbi",
    "dist_cauces",
    "dens_drenaje",
    "dist_vias",
    "dens_vial",
]
REFERENCE_AUC, REFERENCE_BRIER = 0.7723, 0.2003
MINIMUM_GAIN, MINIMUM_DRAWS = 0.03, 8
BASE_PARAMS = dict(modeling.PARAMS)
BASE_TRAIN, BASE_PREDICT = modeling._train, modeling._predict


class Booster:
    """Envuelve un modelo para que el código de entrenamiento lo use igual que a LightGBM."""

    def __init__(self, predict):
        self._predict = predict

    def predict(self, matrix, num_threads=1):
        return self._predict(matrix)

    def model_to_string(self):
        return ""


def lightgbm_with(extra: dict):
    def train(matrix, labels, names, seed, profile=None):
        data = lgb.Dataset(matrix, label=labels, feature_name=names, free_raw_data=True)
        return lgb.train(
            BASE_PARAMS | extra | {"seed": seed}, data, num_boost_round=modeling.ROUNDS
        )

    return train


def logistic(matrix, labels, names, seed, profile=None):
    mean, std = matrix.mean(axis=0), matrix.std(axis=0)
    std[std == 0] = 1.0
    z = (matrix - mean) / std

    def loss(w):
        t = z @ w[:-1] + w[-1]
        p = 1 / (1 + np.exp(-t))
        eps = 1e-12
        value = -np.sum(
            labels * np.log(p + eps) + (1 - labels) * np.log(1 - p + eps)
        ) + 0.5 * np.sum(w[:-1] ** 2)
        grad = np.append(z.T @ (p - labels) + w[:-1], np.sum(p - labels))
        return value, grad

    fit = minimize(loss, np.zeros(z.shape[1] + 1), jac=True, method="L-BFGS-B")
    weights = fit.x
    return Booster(
        lambda m: 1 / (1 + np.exp(-(((m - mean) / std) @ weights[:-1] + weights[-1])))
    )


VARIANTS = {
    "A referencia (LightGBM vigente)": (BASE_TRAIN, BASE_PREDICT),
    "B LightGBM regularizado": (
        lightgbm_with(
            {"num_leaves": 4, "max_depth": 2, "min_data_in_leaf": 20, "lambda_l2": 10.0}
        ),
        BASE_PREDICT,
    ),
    "C regresión logística L2": (
        logistic,
        lambda booster, matrix: booster.predict(matrix),
    ),
    "D bosque aleatorio": (
        lightgbm_with(
            {
                "boosting": "rf",
                "bagging_fraction": 0.632,
                "bagging_freq": 1,
                "feature_fraction": 0.5,
                "num_leaves": 7,
                "min_data_in_leaf": 10,
            }
        ),
        BASE_PREDICT,
    ),
}


def load():
    stack, valid = {}, None
    with rasterio.open(MODEL_DIR / "modelo" / "probabilidad.tif") as src:
        valid = src.read(1) != src.nodata
        left, top = src.transform * (0, 0)
        spec = GridSpec(
            32617,
            12.5,
            left,
            top - src.height * 12.5,
            left + src.width * 12.5,
            top,
            src.width,
            src.height,
        )
    for code in CODES:
        with rasterio.open(MODEL_DIR / "variables" / f"{code}.tif") as src:
            values = src.read(1).astype("float64")
            values[values == src.nodata] = np.nan
            stack[code] = values
    valid &= np.all([np.isfinite(v) for v in stack.values()], axis=0)
    path = max((DATA / "inventario_inundaciones").glob("*.geojson"))
    records = list(gpd.read_file(path).to_crs(spec.epsg).geometry.values)
    return spec, stack, valid, records


def main() -> None:
    spec, stack, valid, records = load()
    water = np.zeros(spec.shape, dtype=bool)
    runs = {}
    for label, (train, predict) in VARIANTS.items():
        modeling._train, modeling._predict = train, predict
        result = modeling.train_susceptibility(
            spec, stack, valid, water, records, modeling.Options(profile="standard")
        )
        pooled = [m for m in result["metrics"] if m["scope"] == "pooled"]
        runs[label] = {"summary": result["summary"], "pooled": pooled}
        s = result["summary"]
        print(
            f"{label}: AUC {s['auc']['mean']} ({s['auc']['min']} a {s['auc']['max']}) · Brier {s['brier']['mean']}"
        )
        print(
            "   AUC por partición:", [f["auc"]["mean"] for f in s["folds"]], flush=True
        )
        if label.startswith("A"):
            if (
                abs(s["auc"]["mean"] - REFERENCE_AUC) > 5e-4
                or abs(s["brier"]["mean"] - REFERENCE_BRIER) > 5e-4
            ):
                raise SystemExit(
                    "La referencia no reproduce el modelo vigente: la comparación no sería válida."
                )
            print("   referencia reproducida; positivas:", s["positive_cells"])
    reference = runs["A referencia (LightGBM vigente)"]["pooled"]
    report = {}
    for label, run in runs.items():
        if label.startswith("A"):
            continue
        difference = np.array(
            [a["auc"] - b["auc"] for a, b in zip(run["pooled"], reference, strict=True)]
        )
        positive = int((difference > 0).sum())
        met = bool(difference.mean() > MINIMUM_GAIN and positive >= MINIMUM_DRAWS)
        print(
            f"{label}: diferencia media {difference.mean():+.4f} · positiva en {positive} de {difference.size} "
            f"sorteos · criterio: {'SE CUMPLE' if met else 'NO SE CUMPLE'}"
        )
        print("   por sorteo:", [round(float(d), 4) for d in difference])
        report[label] = {
            "diferencia_media": float(difference.mean()),
            "sorteos_positivos": positive,
            "cumple": met,
        }
    out = DATA / "analisis_algoritmos_2026-12-07"
    out.mkdir(parents=True, exist_ok=True)
    (out / "resultado.json").write_text(
        json.dumps(
            {
                "ejecuciones": {k: v["summary"] for k, v in runs.items()},
                "comparacion": report,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
