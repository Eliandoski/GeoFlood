"""Análisis declarado: distancia y altura sobre los ríos principales (docs/mejora-del-modelo.md, sección 15).

Añade dos variables al modelo 3 y repite su validación. No escribe en la base ni sustituye a ningún modelo.

    python scripts/analisis/rios_principales.py
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

from algoritmos import DATA, load, modeling  # añade el backend a la ruta de importación
from app.geo.terrain import _to_grid, working_dem
from app.geo.variables import NODATA, distance_raster

NEW = ["dist_rio", "altura_rio"]
REFERENCE_AUC, REFERENCE_BRIER = 0.7723, 0.2003
MINIMUM_GAIN, MINIMUM_DRAWS = 0.03, 8


def main_rivers(epsg: int) -> np.ndarray:
    """Ríos Esmeraldas y Teaone (líneas con ese nombre) y las superficies de río."""
    frame = gpd.read_file(max((DATA / "openstreetmap").glob("cauces_osm_*.geojson"))).to_crs(epsg)
    named = frame.nombre.fillna("").str.contains("Esmeraldas|Tiaone|Teaone", regex=True)
    surface = frame.geom_type.str.contains("Polygon") & (frame.tipo == "river")
    return np.asarray(frame[(frame.tipo == "river") & named | surface].geometry.values, dtype=object)


def new_variables(spec, valid) -> dict:
    rivers = main_rivers(spec.epsg)
    distance = distance_raster(spec, valid, rivers)
    dem, transform = working_dem(max((DATA / "elevacion").glob("ALOS_PALSAR_*.tif")), spec, 30, 2_500_000)
    # Cota del río: la más baja del terreno en un entorno de 3×3 celdas de 30 m, en puntos cada 25 m.
    lines = [g.boundary if shapely.get_dimensions(g) == 2 else g for g in rivers]
    points = shapely.get_coordinates(shapely.segmentize(np.asarray(lines, dtype=object), 25.0))
    columns, rows = (~transform) * (points[:, 0], points[:, 1])
    rows, columns = np.floor(rows).astype(int), np.floor(columns).astype(int)
    inside = (rows > 0) & (rows < dem.shape[0] - 1) & (columns > 0) & (columns < dem.shape[1] - 1)
    level = np.full(points.shape[0], np.nan)
    for i in np.flatnonzero(inside):
        window = dem[rows[i] - 1 : rows[i] + 2, columns[i] - 1 : columns[i] + 2]
        if np.isfinite(window).any():
            level[i] = np.nanmin(window)
    known = np.isfinite(level)
    tree = cKDTree(points[known])
    grid_rows, grid_columns = np.indices(dem.shape)
    x, y = transform * (grid_columns + 0.5, grid_rows + 0.5)
    _, nearest = tree.query(np.column_stack([x.ravel(), y.ravel()]))
    height = dem - level[known][nearest].reshape(dem.shape)
    result = {"dist_rio": distance, "altura_rio": _to_grid(spec, valid, height, transform)}
    return {k: np.where(v == NODATA, np.nan, v.astype("float64")) for k, v in result.items()}


def main() -> None:
    spec, stack, valid, records = load()
    extra = new_variables(spec, valid)
    for code in NEW:
        values = extra[code][valid]
        if not np.isfinite(values).all():
            raise SystemExit(f"{code} no cubre las celdas del modelo: la comparación no sería emparejada.")
        print(f"{code}: mediana {np.median(values):.1f} · de {values.min():.1f} a {values.max():.1f}")
    water = np.zeros(spec.shape, dtype=bool)
    options = modeling.Options()
    runs = {}
    for label, variables in (("modelo 3", stack), ("con ríos principales", stack | extra)):
        result = modeling.train_susceptibility(spec, variables, valid, water, records, options)
        runs[label] = result
        s = result["summary"]
        print(f"{label}: AUC {s['auc']['mean']} ({s['auc']['min']} a {s['auc']['max']}) · Brier {s['brier']['mean']}")
        print("   AUC por partición:", [f["auc"]["mean"] for f in s["folds"]])
        excluded = [k for k, v in result["variable_report"].items() if not v["included"]]
        print("   excluidas por VIF:", excluded)
    base = runs["modelo 3"]["summary"]
    if abs(base["auc"]["mean"] - REFERENCE_AUC) > 5e-4 or abs(base["brier"]["mean"] - REFERENCE_BRIER) > 5e-4:
        raise SystemExit("La referencia no reproduce el modelo 3: la comparación no sería válida.")
    before, after = (
        np.array([m["auc"] for m in runs[k]["metrics"] if m["scope"] == "pooled"]) for k in runs
    )
    difference = after - before
    wins = int((difference > 0).sum())
    met = bool(difference.mean() > MINIMUM_GAIN and wins >= MINIMUM_DRAWS)
    print(f"diferencia media {difference.mean():+.4f} · positiva en {wins} de {difference.size} sorteos")
    print("criterio:", "SE CUMPLE" if met else "NO SE CUMPLE")
    out = DATA / "analisis_rios_2026-12-09"
    out.mkdir(parents=True, exist_ok=True)
    (out / "resultado.json").write_text(
        json.dumps(
            {k: v["summary"] for k, v in runs.items()}
            | {"diferencia": difference.tolist(), "cumple": met},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
