"""RF-012 · Exportación del mapa de clases como polígonos GeoJSON (WGS 84)."""

from pathlib import Path

import rasterio
from rasterio.features import shapes
from rasterio.warp import transform_geom

from .classify import CLASSES


def classes_geojson(path: Path, breaks: list, metadata: dict) -> dict:
    """Un polígono por cada zona continua de una misma clase, con sus límites de probabilidad."""
    with rasterio.open(path, driver="GTiff") as dataset:
        classes = dataset.read(1)
        found = list(shapes(classes, mask=classes > 0, transform=dataset.transform, connectivity=4))
        crs = dataset.crs
        cell_area = abs(dataset.transform.a * dataset.transform.e)
    geometries = transform_geom(crs, "EPSG:4326", [geometry for geometry, _ in found], precision=6) if found else []
    features = []
    for geometry, (original, value) in zip(geometries, found, strict=True):
        number = int(value)
        # Área en la cuadrícula original (metros): exterior menos huecos.
        areas = [abs(_ring_area(ring)) for ring in original["coordinates"]]
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "clase": number,
                    "nombre": CLASSES[number - 1],
                    "probabilidad_desde": breaks[number - 1],
                    "probabilidad_hasta": breaks[number],
                    "area_m2": round(areas[0] - sum(areas[1:]), 2),
                },
            }
        )
    return {"type": "FeatureCollection", "metadata": metadata | {"celda_m2": cell_area}, "features": features}


def _ring_area(ring: list) -> float:
    """Área de un anillo plano (fórmula del cordón), restando el origen para no perder precisión."""
    x0, y0 = ring[0]
    return 0.5 * sum(
        (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) for (x1, y1), (x2, y2) in zip(ring[:-1], ring[1:], strict=True)
    )
