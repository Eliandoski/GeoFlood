"""Prueba del modelo con la inundación detectada por Sentinel-1 el 5 de diciembre de 2026.

Declarada antes de ejecutarse en docs/mejora-del-modelo.md (sección 10). Uso:
    python sentinel1.py <carpeta del modelo> <carpeta de Sentinel-1> <carpeta de variables>
"""

import csv
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from scipy import ndimage
from scipy.spatial import cKDTree

THRESHOLD_DB, DROP_DB, SLOPE_DEG, MIN_PATCH = -18.0, 3.0, 5.0, 5
MIN_FRACTION, BUFFER_M, REFERENCE_M = 0.5, 250.0, 200.0
SEED, BOOT, REFERENCE_SAMPLE, BLOCK_M = 42, 2000, 60000, 1000


def to_db(path):
    with rasterio.open(path) as src:
        data = src.read(1).astype("float64")
        return 10 * np.log10(np.where(data > 0, data, np.nan)), src.transform, src.crs


def auc(positive, negative):
    ranks = np.concatenate([positive, negative]).argsort().argsort() + 1.0
    n, m = len(positive), len(negative)
    return (ranks[:n].sum() - n * (n + 1) / 2) / (n * m)


def main(model, radar, variables):
    probability = rasterio.open(Path(model) / "probabilidad.tif")
    array = probability.read(1, masked=True)
    slope = rasterio.open(Path(variables) / "pendiente.tif").read(1, masked=True)
    before = [
        to_db(Path(radar) / f"antes_{d}_vv.tif") for d in ("20261117", "20261123")
    ]
    during, transform, crs = to_db(Path(radar) / "durante_20261205_vv.tif")
    reference_db = np.nanmedian(np.stack([b[0] for b in before]), axis=0)
    flooded = (
        (during < THRESHOLD_DB)
        & (during - reference_db <= -DROP_DB)
        & (reference_db > THRESHOLD_DB)
    )
    labels, count = ndimage.label(flooded)
    sizes = ndimage.sum(flooded, labels, index=np.arange(1, count + 1))
    flooded &= np.isin(labels, np.flatnonzero(sizes >= MIN_PATCH) + 1)
    print(
        f"Radar: {flooded.sum()} píxeles de 10 m inundados ({flooded.mean() * 100:.2f} % de la ventana)"
    )
    fraction = np.zeros(array.shape, dtype="float32")
    reproject(
        flooded.astype("float32"),
        fraction,
        src_transform=transform,
        src_crs=crs,
        dst_transform=probability.transform,
        dst_crs=probability.crs,
        resampling=Resampling.average,
    )
    valid = ~np.ma.getmaskarray(array)
    gentle = ~np.ma.getmaskarray(slope) & (slope.filled(999) < SLOPE_DEG)
    detected = valid & gentle & (fraction >= MIN_FRACTION)
    print("Celdas detectadas:", int(detected.sum()), "de", int(valid.sum()), "válidas")
    rows, cols = np.nonzero(valid)
    x, y = rasterio.transform.xy(probability.transform, rows, cols, offset="center")
    xy = np.column_stack([x, y])
    training = np.array(
        [
            (float(r["x"]), float(r["y"]))
            for r in csv.DictReader(
                (Path(model) / "conjunto_entrenamiento.csv").open(encoding="utf-8")
            )
            if r["inundada"] == "1"
        ]
    )
    d_train = cKDTree(training).query(xy)[0]
    is_detected = detected[rows, cols]
    d_detected = (
        cKDTree(xy[is_detected]).query(xy)[0]
        if is_detected.any()
        else np.full(len(xy), np.inf)
    )
    scores = array.data[rows, cols].astype("float64")
    positive = is_detected & (d_train > BUFFER_M)
    negative = ~is_detected & (d_train > REFERENCE_M) & (d_detected > REFERENCE_M)
    blocks = (
        np.floor(np.asarray(x) / BLOCK_M) * 100000 + np.floor(np.asarray(y) / BLOCK_M)
    ).astype("int64")
    pos_blocks = np.unique(blocks[positive])
    print(
        f"Detectadas independientes: {int(positive.sum())} celdas en {len(pos_blocks)} bloques de 1 km"
    )
    print(f"Referencia: {int(negative.sum())} celdas")
    if positive.sum() < 2:
        return
    rng = np.random.default_rng(SEED)
    pos_scores, neg_idx = scores[positive], np.flatnonzero(negative)
    neg_idx = rng.choice(
        neg_idx, size=min(REFERENCE_SAMPLE, len(neg_idx)), replace=False
    )
    neg_scores = scores[neg_idx]
    print(
        f"Probabilidad media: detectadas {pos_scores.mean():.3f}; referencia {neg_scores.mean():.3f}"
    )
    point = auc(pos_scores, neg_scores)
    unique = np.unique(blocks[positive | negative])
    by_block = {
        b: (scores[positive & (blocks == b)], scores[negative & (blocks == b)])
        for b in unique
    }
    boot = []
    for _ in range(BOOT):
        picked = rng.choice(unique, size=len(unique), replace=True)
        p = np.concatenate([by_block[b][0] for b in picked])
        n = np.concatenate([by_block[b][1] for b in picked])
        if len(p) and len(n):
            boot.append(auc(p, n[: REFERENCE_SAMPLE * 2]))
    low, high = np.percentile(boot, [2.5, 97.5])
    print(f"AUC {point:.3f}; IC95 % por bloques {low:.3f} a {high:.3f}")
    met = positive.sum() >= 200 and len(pos_blocks) >= 5 and point > 0.70 and low > 0.5
    print("Criterio de generalización:", "SE CUMPLE" if met else "NO se cumple")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
