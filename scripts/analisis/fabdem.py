"""Análisis declarado: ¿mejora el modelo con el terreno FABDEM? (docs/mejora-del-modelo.md, sección 8).

Cambia solo el archivo de elevación de elevación, pendiente, TWI y SPI. Usa los archivos locales de
`datos/` y el mismo código de cálculo y entrenamiento que el servidor. No escribe en la base ni
sustituye a ningún modelo. Antes hay que bajar las teselas con `scripts/datos/descargar_fabdem.py` en
`datos/elevacion_fabdem/teselas`. Desde la raíz del repositorio:

    python scripts/analisis/fabdem.py
"""

import hashlib
import json
from datetime import date

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.merge import merge

# El orden importa: `hand` añade el backend a la ruta antes de importar `app`.
# isort: off
from hand import BASE, DATA, MINIMUM_DRAWS, MINIMUM_GAIN, latest  # añade el backend a la ruta de importación

from app.geo import modeling
from app.geo.grid import GridSpec, perimeter_mask
from app.geo.terrain import NODATA, compute_terrain
from app.geo.variables import statistics, write_variable
# isort: on

TERRAIN = ["elevacion", "pendiente", "twi", "spi"]


def merged_tiles(out):
    """Une las teselas sin remuestrear ni cambiar valores."""
    tiles = sorted(DATA.glob("elevacion_fabdem/teselas/*_FABDEM_V1-2.tif"))
    if not tiles:
        raise SystemExit("Faltan las teselas en datos/elevacion_fabdem/teselas")
    with rasterio.open(tiles[0]) as first:
        profile = first.profile
        nodata = first.nodata
    values, transform = merge(tiles, nodata=nodata)
    profile.update(
        driver="GTiff", height=values.shape[1], width=values.shape[2], transform=transform, compress="deflate"
    )
    path = out / "fabdem_union.tif"
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(values)
    return path, {t.name: hashlib.sha256(t.read_bytes()).hexdigest() for t in tiles}


def terrain(path, spec, mask):
    layers, warnings = compute_terrain(path, spec, mask, 30, 2_500_000)
    values = {code: np.where(v == NODATA, np.nan, v.astype("float64")) for code, _, _, v, _ in layers}
    return values, layers, warnings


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
    out = DATA / f"analisis_fabdem_{date.today().isoformat()}"
    out.mkdir(parents=True, exist_ok=True)

    # Comprobación: este código, con el DEM actual, debe reproducir las variables guardadas.
    current, _, _ = terrain(latest("elevacion/ALOS_PALSAR_*.tif"), spec, mask)
    for code in TERRAIN:
        both = np.isfinite(current[code]) & np.isfinite(stack[code])
        gap = np.abs(current[code][both] - stack[code][both])
        same_cells = int((np.isfinite(current[code]) != np.isfinite(stack[code]))[mask].sum())
        print(f"reproducción {code}: diferencia máxima {gap.max():.6g} · celdas con dato distinto {same_cells}")

    path, tiles = merged_tiles(out)
    new, layers, warnings = terrain(path, spec, mask)
    for code, _, _, values, _ in layers:
        write_variable(spec, values, out / f"{code}.tif", {"GEOFLOOD_VARIABLE": code, "GEOFLOOD_ANALYSIS": "declarado"})
        both = mask & np.isfinite(new[code]) & np.isfinite(stack[code])
        correlation = np.corrcoef(new[code][both], stack[code][both])[0, 1]
        print(f"{code}: {statistics(values)} · correlación con la actual {correlation:.3f}")
    for warning in warnings:
        print("aviso:", warning["message"])

    water = modeling.water_from_raster(latest("sentinel2/*/bandas_originales/SCL.tif"), spec)[0]
    channels = gpd.read_file(latest("openstreetmap/cauces_*.geojson")).to_crs(spec.epsg).geometry.values
    water |= modeling.water_from_polygons(spec, channels)
    records = list(gpd.read_file(latest("inventario_inundaciones/*.geojson")).to_crs(spec.epsg).geometry.values)
    replaced = stack | {code: new[code] for code in TERRAIN}
    previous = mask & np.all([np.isfinite(v) for v in stack.values()], axis=0) & ~water
    valid = previous & np.all([np.isfinite(replaced[code]) for code in TERRAIN], axis=0)
    print(f"celdas válidas: {int(valid.sum()):,} (con el DEM actual solo: {int(previous.sum()):,})")

    runs = {}
    for label, used in (("DEM actual", stack), ("FABDEM", replaced)):
        result = modeling.train_susceptibility(spec, used, valid, water & mask, records, modeling.Options())
        cells = [tuple(row[:8]) for row in result["dataset_rows"]]
        runs[label] = {
            "summary": result["summary"],
            "pooled": [m for m in result["metrics"] if m["scope"] == "pooled"],
            "variables": result["variables"],
            "report": result["variable_report"],
            "muestra": hashlib.sha256(json.dumps(cells).encode()).hexdigest(),
        }
    before, after = runs["DEM actual"], runs["FABDEM"]
    if before["muestra"] != after["muestra"]:
        raise SystemExit("Las muestras difieren: la comparación no sería emparejada.")

    difference = np.array([a["auc"] - b["auc"] for a, b in zip(after["pooled"], before["pooled"], strict=True)])
    positive = int((difference > 0).sum())
    met = bool(difference.mean() > MINIMUM_GAIN and positive >= MINIMUM_DRAWS)
    for label, run in runs.items():
        s = run["summary"]
        print(
            f"{label}: AUC {s['auc']['mean']} ({s['auc']['min']} a {s['auc']['max']}) · Brier {s['brier']['mean']} · "
            f"{len(run['variables'])} variables"
        )
        print("   AUC por partición:", [f["auc"]["mean"] for f in s["folds"]])
        print(
            "   excluidas:",
            {k: (v["vif"], v["excluded_in_folds"]) for k, v in run["report"].items() if not v["included"]},
        )
    print("diferencia de AUC por sorteo:", [round(float(d), 4) for d in difference])
    print(
        f"diferencia media {difference.mean():+.4f} · positiva en {positive} de {difference.size} sorteos · "
        f"criterio (> {MINIMUM_GAIN} y >= {MINIMUM_DRAWS}): {'SE CUMPLE' if met else 'NO SE CUMPLE'}"
    )
    (out / "resultado.json").write_text(
        json.dumps(
            {
                "teselas_sha256": tiles,
                "celdas_validas": int(valid.sum()),
                "ejecuciones": {k: {"summary": v["summary"], "pooled": v["pooled"]} for k, v in runs.items()},
                "variables": {k: v["report"] for k, v in runs.items()},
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
