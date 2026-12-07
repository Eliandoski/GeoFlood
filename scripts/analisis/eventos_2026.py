"""Prueba independiente del modelo con los barrios inundados de septiembre a diciembre de 2026.

Declarada antes de ejecutarse en docs/mejora-del-modelo.md (sección 9). Uso:
    python eventos_2026.py <carpeta del modelo> <overpass.json>
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

NAMES = [
    "Las 50 Casas",
    "La Tolita 1",
    "Barrio Codesa",
    "Barrio Gatazo",
    "Barrio La Primavera",
    "31 de Mayo",
    "Ciudadela La Victoria",
    "Ciudadela La Nueva Concordia",
    "Sihabitad",
]
RADIUS_M, CELL_M, SEED, BOOT = 250, 12.5, 42, 2000
REFERENCE_SAMPLE = 20000


def disc_max(array, rows, cols, radius):
    offsets = [
        (i, j)
        for i in range(-radius, radius + 1)
        for j in range(-radius, radius + 1)
        if i * i + j * j <= radius**2
    ]
    out = np.full(len(rows), -1.0)
    for i, j in offsets:
        r, c = rows + i, cols + j
        ok = (r >= 0) & (r < array.shape[0]) & (c >= 0) & (c < array.shape[1])
        values = np.full(len(rows), -1.0)
        values[ok] = np.where(array.mask[r[ok], c[ok]], -1.0, array.data[r[ok], c[ok]])
        out = np.maximum(out, values)
    return out


def auc(positive, negative):
    ranks = np.concatenate([positive, negative]).argsort().argsort() + 1.0
    n, m = len(positive), len(negative)
    return (ranks[:n].sum() - n * (n + 1) / 2) / (n * m)


def main(model, overpass):
    elements = json.loads(Path(overpass).read_text(encoding="utf-8"))["elements"]
    found = {}
    for e in elements:
        name = (e.get("tags") or {}).get("name")
        if name in NAMES and e["type"] == "node" and name not in found:
            found[name] = (e["lon"], e["lat"])
    probability = rasterio.open(Path(model) / "probabilidad.tif")
    classes = rasterio.open(Path(model) / "clases.tif").read(1)
    array = probability.read(1, masked=True)
    to_utm = Transformer.from_crs(4326, probability.crs, always_xy=True)
    positives = np.array(
        [
            (float(r["x"]), float(r["y"]))
            for r in csv.DictReader(
                (Path(model) / "conjunto_entrenamiento.csv").open(encoding="utf-8")
            )
            if r["inundada"] == "1"
        ]
    )
    radius = int(RADIUS_M / CELL_M)
    valid = array.compressed()
    rows = []
    for name in NAMES:
        if name not in found:
            rows.append((name, None))
            continue
        x, y = to_utm.transform(*found[name])
        near = float(np.min(np.hypot(positives[:, 0] - x, positives[:, 1] - y)))
        r, c = probability.index(x, y)
        score = float(disc_max(array, np.array([r]), np.array([c]), radius)[0])
        rows.append((name, (x, y, near, r, c, score)))
    independent = [(n, v) for n, v in rows if v and v[2] > RADIUS_M and v[5] >= 0]
    print("Barrios ubicados:", sum(1 for _, v in rows if v), "de", len(NAMES))
    for n, v in rows:
        if not v:
            print(f"  {n}: sin ubicación")
            continue
        pct = float((valid < max(v[5], 0)).mean() * 100) if v[5] >= 0 else float("nan")
        tag = "independiente" if v in [w for _, w in independent] else "EXCLUIDO"
        print(
            f"  {n}: positiva más cercana {v[2]:.0f} m; máx. en {RADIUS_M} m = {v[5]:.3f} "
            f"(pct de celdas {pct:.1f}); clase en el punto {int(classes[v[3], v[4]])} en el punto; {tag}"
        )
    print("Independientes:", len(independent))
    rng = np.random.default_rng(SEED)
    barrio_xy = np.array([(v[0], v[1]) for _, v in rows if v])
    pos_all = np.vstack([positives, barrio_xy])
    vr, vc = np.nonzero(~array.mask)
    x, y = rasterio.transform.xy(probability.transform, vr, vc, offset="center")
    xy = np.column_stack([x, y])
    keep = np.ones(len(xy), bool)
    for start in range(0, len(xy), 20000):
        chunk = xy[start : start + 20000]
        d = np.sqrt(((chunk[:, None, :] - pos_all[None, :, :]) ** 2).sum(-1)).min(1)
        keep[start : start + 20000] = d > 200
    pool = np.flatnonzero(keep)
    pick = rng.choice(pool, size=min(REFERENCE_SAMPLE, len(pool)), replace=False)
    reference = disc_max(array, vr[pick], vc[pick], radius)
    reference = reference[reference >= 0]
    print(
        "Celdas de referencia:",
        len(reference),
        "mediana",
        round(float(np.median(reference)), 3),
    )
    if len(independent) < 2:
        return
    scores = np.array([v[5] for _, v in independent])
    for n, v in independent:
        print(
            f"  percentil frente a la referencia {n}: {(reference < v[5]).mean() * 100:.1f}"
        )
    print(
        "Mediana de percentiles:",
        round(float(np.median([(reference < s).mean() * 100 for s in scores])), 1),
    )
    if len(independent) < 8:
        print("Menos de 8 barrios independientes: no se calcula el AUC (declarado).")
        return
    point = auc(scores, reference)
    boot = []
    for _ in range(BOOT):
        s = rng.choice(scores, size=len(scores), replace=True)
        r = rng.choice(reference, size=len(reference), replace=True)
        boot.append(auc(s, r))
    print(
        f"AUC {point:.3f}; IC95 % {np.percentile(boot, 2.5):.3f} a {np.percentile(boot, 97.5):.3f}"
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
