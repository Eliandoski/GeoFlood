"""Análisis declarado: ¿mejora el modelo al añadir HAND? (docs/mejora-del-modelo.md, sección 7).

Usa los archivos locales de `datos/` y el mismo código de entrenamiento que el servidor. No escribe en
la base ni sustituye a ningún modelo. Desde la raíz del repositorio, con las dependencias del backend:

    python scripts/analisis/hand.py
"""

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from app.geo import modeling  # noqa: E402
from app.geo.grid import GridSpec, perimeter_mask  # noqa: E402
from app.geo.hand import compute_hand  # noqa: E402
from app.geo.variables import statistics, write_variable  # noqa: E402

DATA = REPO / "datos"
BASE = ["elevacion", "pendiente", "twi", "spi", "ndvi", "ndbi", "dist_cauces", "dens_drenaje", "dist_vias", "dens_vial"]
# Criterio fijado en la declaración previa.
MINIMUM_GAIN = 0.03
MINIMUM_DRAWS = 8


def latest(pattern: str) -> Path:
    found = sorted(DATA.glob(pattern))
    if not found:
        raise SystemExit(f"Falta datos/{pattern}")
    return found[-1]


def main() -> None:
    variables = latest("variables_completas_*")
    stack = {}
    for code in BASE:
        with rasterio.open(variables / f"{code}.tif") as src:
            values = src.read(1).astype("float64")
            values[values == src.nodata] = np.nan
            stack[code] = values
            left, top = src.transform * (0, 0)
            spec = GridSpec(
                32617, 12.5, left, top - src.height * 12.5, left + src.width * 12.5, top, src.width, src.height
            )
    perimeter = gpd.read_file(latest("perimetro/*.geojson")).to_crs(spec.epsg).geometry.union_all()
    mask = perimeter_mask(spec, perimeter)

    dem = latest("elevacion/ALOS_PALSAR_*.tif")
    code, name, unit, hand, parameters = compute_hand(dem, spec, mask)
    out = DATA / f"analisis_hand_{date.today().isoformat()}"
    out.mkdir(parents=True, exist_ok=True)
    write_variable(spec, hand, out / "hand.tif", {"GEOFLOOD_VARIABLE": code, "GEOFLOOD_ANALYSIS": "declarado"})

    water = modeling.water_from_raster(latest("sentinel2/*/bandas_originales/SCL.tif"), spec)[0]
    channels = gpd.read_file(latest("openstreetmap/cauces_*.geojson")).to_crs(spec.epsg).geometry.values
    water |= modeling.water_from_polygons(spec, channels)
    records = list(gpd.read_file(latest("inventario_inundaciones/*.geojson")).to_crs(spec.epsg).geometry.values)
    base_valid = mask & np.all([np.isfinite(v) for v in stack.values()], axis=0) & ~water
    with_hand = stack | {"hand": np.where(hand == -9999, np.nan, hand.astype("float64"))}
    valid = base_valid & np.isfinite(with_hand["hand"])
    if valid.sum() != base_valid.sum():
        raise SystemExit("HAND cambia las celdas válidas: la comparación no sería emparejada.")

    runs = {}
    for label, used in (("sin HAND", stack), ("con HAND", with_hand)):
        result = modeling.train_susceptibility(spec, used, valid, water & mask, records, modeling.Options())
        cells = [tuple(row[:8]) for row in result["dataset_rows"]]
        runs[label] = {
            "summary": result["summary"],
            "pooled": [m for m in result["metrics"] if m["scope"] == "pooled"],
            "variables": result["variables"],
            "report": result["variable_report"],
            "muestra": hashlib.sha256(json.dumps(cells).encode()).hexdigest(),
        }
    before, after = runs["sin HAND"], runs["con HAND"]
    if before["muestra"] != after["muestra"]:
        raise SystemExit("Las muestras difieren: la comparación no sería emparejada.")

    difference = np.array([a["auc"] - b["auc"] for a, b in zip(after["pooled"], before["pooled"], strict=True)])
    positive = int((difference > 0).sum())
    met = bool(difference.mean() > MINIMUM_GAIN and positive >= MINIMUM_DRAWS)

    print(f"HAND: {parameters['drainage_cells']:,} celdas de drenaje; en el área {statistics(hand)}")
    for label, run in runs.items():
        s = run["summary"]
        print(
            f"{label}: AUC {s['auc']['mean']} ({s['auc']['min']} a {s['auc']['max']}) · Brier {s['brier']['mean']} · "
            f"{len(run['variables'])} variables: {run['variables']}"
        )
        print("   AUC por partición:", [f["auc"]["mean"] for f in s["folds"]])
    excluded = {k: v for k, v in after["report"].items() if not v["included"]}
    print("VIF de HAND:", after["report"]["hand"], "· excluidas:", excluded)
    print("diferencia de AUC por sorteo:", [round(float(d), 4) for d in difference])
    print(
        f"diferencia media {difference.mean():+.4f} · positiva en {positive} de {difference.size} sorteos · "
        f"criterio (> {MINIMUM_GAIN} y >= {MINIMUM_DRAWS}): {'SE CUMPLE' if met else 'NO SE CUMPLE'}"
    )
    (out / "resultado.json").write_text(
        json.dumps(
            {
                "parametros_hand": parameters,
                "dem_sha256": hashlib.sha256(dem.read_bytes()).hexdigest(),
                "ejecuciones": {k: {"summary": v["summary"], "pooled": v["pooled"]} for k, v in runs.items()},
                "variables_excluidas": excluded,
                "diferencia_auc": [float(d) for d in difference],
                "diferencia_media": float(difference.mean()),
                "sorteos_positivos": positive,
                "criterio_cumplido": met,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print("guardado en", out)


if __name__ == "__main__":
    main()
