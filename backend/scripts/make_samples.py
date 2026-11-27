"""Genera material SINTÉTICO de prueba en `samples/`. No representa límites ni mediciones reales.

python backend/scripts/make_samples.py
"""

import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
NOTE = "MATERIAL DE PRUEBA SINTÉTICO. No es el perímetro oficial ni un dato real."

# Octógono deliberadamente esquemático sobre la ciudad: no sigue calles, ríos ni límites reales.
RING = [
    [-79.668, 0.948], [-79.652, 0.942], [-79.636, 0.949], [-79.630, 0.962],
    [-79.637, 0.976], [-79.653, 0.982], [-79.667, 0.975], [-79.673, 0.961], [-79.668, 0.948],
]  # fmt: skip


def collection(features: list) -> dict:
    return {"type": "FeatureCollection", "features": features}


def feature(geometry: dict, **properties) -> dict:
    return {
        "type": "Feature",
        "properties": {"material_prueba": True, "nota": NOTE, **properties},
        "geometry": geometry,
    }


def write_json(name: str, document: dict) -> None:
    (SAMPLES / name).write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_raster(name: str, data: np.ndarray, west: float, north: float, step: float, nodata: float) -> None:
    with rasterio.open(
        SAMPLES / name,
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        count=1,
        dtype=data.dtype.name,
        crs="EPSG:4326",
        transform=from_origin(west, north, step, step),
        nodata=nodata,
        compress="deflate",
    ) as dataset:
        dataset.write(data, 1)
        dataset.update_tags(GEOFLOOD_MATERIAL_PRUEBA="true", NOTA=NOTE)


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    write_json(
        "PRUEBA_sintetica_perimetro.geojson",
        collection([feature({"type": "Polygon", "coordinates": [RING]}, nombre="Perímetro sintético")]),
    )
    # Polígono en forma de lazo: se cruza consigo mismo y debe rechazarse.
    bowtie = [[-79.66, 0.95], [-79.64, 0.97], [-79.64, 0.95], [-79.66, 0.97], [-79.66, 0.95]]
    write_json(
        "PRUEBA_invalida_autointerseccion.geojson",
        collection([feature({"type": "Polygon", "coordinates": [bowtie]})]),
    )
    write_json(
        "PRUEBA_sintetica_cauces.geojson",
        collection(
            [
                feature({"type": "LineString", "coordinates": [[-79.67, 0.955], [-79.652, 0.962], [-79.633, 0.958]]}),
                feature({"type": "LineString", "coordinates": [[-79.65, 0.945], [-79.652, 0.962], [-79.646, 0.979]]}),
            ]
        ),
    )

    # Elevación de ~30 m con un hueco sin datos en el centro.
    step = 0.00027
    columns, rows = 200, 190
    x, y = np.meshgrid(np.linspace(0, 1, columns), np.linspace(0, 1, rows))
    elevation = (5 + 60 * y + 8 * np.sin(6 * x) * np.cos(5 * y)).astype("float32")
    elevation[(x - 0.5) ** 2 + (y - 0.5) ** 2 < 0.012] = -32768.0
    write_raster("PRUEBA_sintetica_elevacion.tif", elevation, -79.677, 0.986, step, -32768.0)

    # Precipitación gruesa (~1,1 km) con una celda sin datos.
    rain = (20 + np.arange(36, dtype="float32").reshape(6, 6)).astype("float32")
    rain[2, 3] = -9999.0
    write_raster("PRUEBA_sintetica_precipitacion.tif", rain, -79.68, 0.99, 0.01, -9999.0)
    # Imagen tipo Sentinel-2 (reflectancia × 10000) con bandas B04, B08 y B11 y una zona sin datos.
    size = 600
    x, y = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size))
    bands = np.stack([400 + 900 * x, 3200 - 1800 * x, 1500 + 1200 * y]).astype("uint16")
    bands[:, 270:300, 270:300] = 0
    with rasterio.open(
        SAMPLES / "PRUEBA_sintetica_sentinel2.tif",
        "w",
        driver="GTiff",
        width=size,
        height=size,
        count=3,
        dtype="uint16",
        crs="EPSG:32617",
        transform=from_origin(647500, 108800, 10, 10),
        nodata=0,
        compress="deflate",
        predictor=2,
    ) as dataset:
        dataset.write(bands)
        for index, name in enumerate(("B04", "B08", "B11"), start=1):
            dataset.set_band_description(index, name)
        dataset.update_tags(GEOFLOOD_MATERIAL_PRUEBA="true", NOTA=NOTE)
    print(f"Muestras escritas en {SAMPLES}")


if __name__ == "__main__":
    main()
