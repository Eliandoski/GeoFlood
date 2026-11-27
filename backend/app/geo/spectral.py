"""RF-005 · NDVI y NDBI a partir de una imagen Sentinel-2 cuyas bandas se identifican por su descripción.

Requisitos del archivo: bandas descritas como B04, B08 y B11, en **reflectancia sin desfase**
(para el nivel L2A reciente, reflectancia × 10000 con el +1000 ya restado), y nubes como NoData.
"""

from pathlib import Path

import numpy as np
import rasterio

from .common import ValidationFailure, issue
from .grid import GridSpec
from .raster import normalize_raster

NODATA = -9999.0
REQUIRED = ("B04", "B08", "B11")


def band_numbers(descriptions) -> dict:
    found = {str(name).strip().upper(): index for index, name in enumerate(descriptions, start=1) if name}
    missing = [name for name in REQUIRED if name not in found]
    if missing:
        raise ValidationFailure(
            "missing_bands",
            f"La imagen no identifica las bandas {', '.join(missing)}. Cada banda debe llevar su nombre "
            "(B04, B08, B11) en la descripción del GeoTIFF.",
        )
    return {name: found[name] for name in REQUIRED}


def normalized_difference(first: np.ndarray, second: np.ndarray, valid: np.ndarray) -> np.ndarray:
    total = first + second
    usable = valid & (total > 0)
    result = np.full(first.shape, NODATA, dtype="float32")
    result[usable] = (first[usable] - second[usable]) / total[usable]
    return result


def compute_indices(path: Path, spec: GridSpec, mask: np.ndarray, workdir: Path):
    """Alinea las bandas a la cuadrícula (conservando NoData) y calcula los índices."""
    with rasterio.open(path, driver="GTiff") as src:
        numbers = band_numbers(src.descriptions)
    aligned = workdir / "satelite_alineado.tif"
    report = normalize_raster(path, aligned, spec, mask, "continuous", {})
    with rasterio.open(aligned) as dataset:
        red, nir, swir = (dataset.read(numbers[name]).astype("float32") for name in REQUIRED)
        nodata = dataset.nodata
    valid = mask & (red != nodata) & (nir != nodata) & (swir != nodata)
    if not valid.any():
        raise ValidationFailure("no_data_in_perimeter", "La imagen no tiene datos utilizables dentro del perímetro.")
    warnings = []
    covered = 100 * float(valid.sum()) / float(mask.sum())
    if covered < 100:
        warnings.append(
            issue("image_coverage", f"NDVI y NDBI con datos en el {covered:.2f} % de las celdas; el resto es NoData.")
        )
    common = {"resampling": report["processing"]["resampling"], "bands": numbers}
    return [
        (
            "ndvi",
            "NDVI (vegetación)",
            "índice",
            normalized_difference(nir, red, valid),
            common | {"formula": "(B08 − B04) / (B08 + B04)"},
        ),
        (
            "ndbi",
            "NDBI (zonas construidas)",
            "índice",
            normalized_difference(swir, nir, valid),
            common | {"formula": "(B11 − B08) / (B11 + B08)"},
        ),
    ], warnings
