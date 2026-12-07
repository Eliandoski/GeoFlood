"""Módulo 4 · Mapa de cinco clases y explicación SHAP a partir de un modelo recién entrenado."""

import json
import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
import rasterio

from .geo.classify import class_table, classify, jenks_breaks, write_classes
from .geo.common import issue
from .geo.explain import contributions, summarize
from .geo.export import classes_geojson
from .geo.grid import GridSpec
from .geo.variables import CLASS_HEX, NODATA, write_class_preview

log = logging.getLogger("geoflood.products")

MAX_POLYGON_BYTES = 40 * 1024 * 1024  # el almacenamiento admite 50 MiB por archivo
CLASS_METHOD = "Rupturas naturales de Fisher-Jenks sobre la probabilidad de las celdas válidas"
EXPLANATION_METHOD = "TreeSHAP incorporado en LightGBM; promedio de los modelos, en escala de log-odds"


def write_explanation(spec: GridSpec, bands: list, valid: np.ndarray, destination: Path, tags: dict) -> None:
    """GeoTIFF con una banda por dato para consultar una celda: [(descripción, valores de las celdas válidas)]."""
    with rasterio.open(
        destination,
        "w",
        driver="GTiff",
        width=spec.width,
        height=spec.height,
        count=len(bands),
        dtype="float32",
        crs=spec.crs,
        transform=spec.transform,
        nodata=NODATA,
        compress="deflate",
        predictor=3,
        interleave="band",
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as dataset:
        for number, (description, values) in enumerate(bands, start=1):
            layer = np.full(spec.shape, NODATA, dtype="float32")
            layer[valid] = values
            dataset.write(layer, number)
            dataset.set_band_description(number, description)
        dataset.update_tags(**tags)


def build_products(
    spec: GridSpec,
    stack: dict,
    result: dict,
    seed: int,
    workdir: Path,
    store: Callable[[Path, str], dict],
    tags: dict,
    progress: Callable[[str], None] = log.info,
) -> dict:
    """Genera y guarda el mapa clasificado y las contribuciones. Devuelve lo que se registra en la base."""
    probability = result["probability"]
    valid = probability != NODATA
    values = probability[valid]
    breaks, fit = jenks_breaks(values)
    classes = classify(probability, valid, breaks)
    table = class_table(classes, breaks, spec.resolution_m**2)

    raster = workdir / "clases.tif"
    write_classes(spec, classes, raster, tags | {"GEOFLOOD_CLASS_BREAKS": ",".join(f"{b:.8f}" for b in breaks)})
    preview = workdir / "clases.png"
    view = write_class_preview(spec, classes, preview)
    classified = {"kind": "classes"} | store(raster, "image/tiff")
    classified |= {
        "preview_path": store(preview, "image/png")["object_path"],
        "preview_bounds": view["bounds"],
        "scale": {"colors": CLASS_HEX, "labels": [row["name"] for row in table]},
        "stats": {"min": 1, "max": len(table), "gvf": round(fit, 4), "valid_cells": int(values.size)},
        "breaks": breaks,
        "classes": table,
    }

    polygons, polygon_warnings = prepare_polygons(raster, breaks, workdir, store)

    codes = result["variables"]
    features = np.column_stack([stack[code][valid] for code in codes]).astype("float64")
    explained = contributions(result["models"], features, seed, progress)
    bands = [("probability", values), ("class", classes[valid])]
    bands += [(f"shap:{code}", explained["values"][:, i]) for i, code in enumerate(codes)]
    bands += [(f"value:{code}", features[:, i]) for i, code in enumerate(codes)]
    stored = workdir / "explicacion.tif"
    write_explanation(spec, bands, valid, stored, tags | {"GEOFLOOD_BASE_VALUE": repr(explained["base"])})

    return {
        "map": classified,
        "asset": {"kind": "contributions"} | store(stored, "image/tiff"),
        "polygons": polygons,
        "shap": summarize(codes, features, explained["values"]),
        "summary": {
            "classification": {
                "method": CLASS_METHOD,
                "breaks": breaks,
                "gvf": round(fit, 4),
                "classes": table,
            },
            "explanation": {
                "method": EXPLANATION_METHOD,
                "units": "log-odds",
                "base": explained["base"],
                "checks": explained["checks"],
                "variables": codes,
            },
        },
        "warnings": [
            issue(
                "relative_classes",
                "Las cinco clases se cortan sobre los valores de este modelo: «alta» no equivale a «alta» en otro.",
            ),
            *polygon_warnings,
        ],
    }


def prepare_polygons(raster: Path, breaks: list, workdir: Path, store: Callable[[Path, str], dict]):
    """Guarda los polígonos de clase (GeoJSON) para que WFS y la exportación no vectoricen en cada consulta.

    Si el archivo supera el límite de almacenamiento no se guarda: el servicio sigue calculándolo al consultar.
    """
    document = classes_geojson(raster, breaks, {})
    destination = workdir / "clases.geojson"
    destination.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if destination.stat().st_size > MAX_POLYGON_BYTES:
        return None, [
            issue(
                "polygons_not_stored",
                "Los polígonos del mapa superan el tamaño que se puede guardar; se calcularán al consultar.",
            )
        ]
    return {"kind": "class_polygons"} | store(destination, "application/json"), []
