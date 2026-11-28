"""RF-005 (primera parte) · Distancias y densidades de cauces y vías sobre la cuadrícula común.

- **Distancia:** euclidiana exacta, en metros, del centro de cada celda al elemento más cercano
  (0 dentro de un polígono de agua). Se usan todos los elementos, también los de fuera del perímetro.
- **Densidad:** longitud de líneas dentro de un círculo de radio R centrado en la celda, dividida
  por el área del círculo (km/km²). Los contornos de polígonos no cuentan como longitud.
"""

import math
import warnings
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.errors import NotGeoreferencedWarning
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds

from .common import ValidationFailure, issue
from .grid import GridSpec

NODATA = -9999.0
SEGMENT_M = 1.0  # las líneas se reparten en tramos de 1 m para asignarlas a celdas
CHUNK = 100_000

SOURCES = {
    "waterways": {
        "distance": ("dist_cauces", "Distancia a cauces"),
        "density": ("dens_drenaje", "Densidad de drenaje"),
    },
    "road_network": {"distance": ("dist_vias", "Distancia a vías"), "density": ("dens_vial", "Densidad vial")},
}

# Rampa secuencial de un solo tono: más oscuro = valor mayor.
RAMP = np.array([(204, 227, 253), (157, 200, 247), (81, 156, 237), (35, 112, 205), (15, 74, 150)], dtype="float64")
RAMP_HEX = ["#cce3fd", "#9dc8f7", "#519ced", "#2370cd", "#0f4a96"]
# Cinco clases ordenadas: mismo tono, empezando más oscuro para que la primera se distinga del fondo.
CLASS_HEX = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"]
CLASS_COLOURS = np.array([[int(h[i : i + 2], 16) for i in (1, 3, 5)] for h in CLASS_HEX], dtype="uint8")


def cell_centres(spec: GridSpec, mask: np.ndarray):
    rows, columns = np.nonzero(mask)
    x = spec.xmin + (columns + 0.5) * spec.resolution_m
    y = spec.ymax - (rows + 0.5) * spec.resolution_m
    return x, y


def distance_raster(spec: GridSpec, mask: np.ndarray, geometries: np.ndarray) -> np.ndarray:
    tree = shapely.STRtree(geometries)
    x, y = cell_centres(spec, mask)
    values = np.empty(x.size, dtype="float64")
    for start in range(0, x.size, CHUNK):
        points = shapely.points(x[start : start + CHUNK], y[start : start + CHUNK])
        index, distance = tree.query_nearest(points, return_distance=True, all_matches=False)
        values[start + index[0]] = distance
    result = np.full(spec.shape, NODATA, dtype="float32")
    result[mask] = values
    return result


def line_length_per_cell(spec: GridSpec, geometries: np.ndarray, pad: int) -> np.ndarray:
    """Metros de línea en cada celda de la cuadrícula ampliada `pad` celdas por lado."""
    height, width = spec.height + 2 * pad, spec.width + 2 * pad
    x0, y0 = spec.xmin - pad * spec.resolution_m, spec.ymax + pad * spec.resolution_m
    lengths = np.zeros(height * width, dtype="float64")
    lines = shapely.get_parts(geometries)
    lines = lines[shapely.get_dimensions(lines) == 1]
    for batch in range(0, len(lines), 2000):
        coords, owner = shapely.get_coordinates(lines[batch : batch + 2000], return_index=True)
        same = owner[1:] == owner[:-1]
        start, end = coords[:-1][same], coords[1:][same]
        if not len(start):
            continue
        size = np.hypot(*(end - start).T)
        pieces = np.maximum(np.ceil(size / SEGMENT_M).astype("int64"), 1)
        owner_of_piece = np.repeat(np.arange(len(size)), pieces)
        first = np.repeat(np.cumsum(pieces) - pieces, pieces)
        fraction = (np.arange(owner_of_piece.size) - first + 0.5) / pieces[owner_of_piece]
        midpoint = start[owner_of_piece] + (end - start)[owner_of_piece] * fraction[:, None]
        column = np.floor((midpoint[:, 0] - x0) / spec.resolution_m).astype("int64")
        row = np.floor((y0 - midpoint[:, 1]) / spec.resolution_m).astype("int64")
        inside = (column >= 0) & (column < width) & (row >= 0) & (row < height)
        lengths += np.bincount(
            row[inside] * width + column[inside],
            weights=(size / pieces)[owner_of_piece][inside],
            minlength=height * width,
        )
    return lengths.reshape(height, width)


def density_raster(spec: GridSpec, mask: np.ndarray, geometries: np.ndarray, radius_m: float):
    """Devuelve (densidad km/km², área efectiva de la ventana en m²)."""
    pad = math.ceil(radius_m / spec.resolution_m)
    lengths = line_length_per_cell(spec, geometries, pad)
    offset = np.arange(-pad, pad + 1) * spec.resolution_m
    kernel = (np.hypot(*np.meshgrid(offset, offset)) <= radius_m).astype("float64")
    window_area = kernel.sum() * spec.resolution_m**2
    # Convolución por FFT con relleno suficiente para que no haya «envoltura» circular.
    shape = tuple(a + b - 1 for a, b in zip(lengths.shape, kernel.shape, strict=True))
    total = np.fft.irfft2(np.fft.rfft2(lengths, shape) * np.fft.rfft2(kernel, shape), shape)
    start = 2 * pad
    window = total[start : start + spec.height, start : start + spec.width]
    density = np.where(window < 1e-6, 0.0, window) / window_area * 1000.0
    result = np.full(spec.shape, NODATA, dtype="float32")
    result[mask] = density[mask]
    return result, window_area


def edge_warnings(spec: GridSpec, mask, geometries, distance, radius_m: float, label: str) -> list:
    """Avisa cuando los datos no se extienden lo suficiente alrededor del perímetro."""
    minx, miny, maxx, maxy = shapely.total_bounds(geometries)
    x, y = cell_centres(spec, mask)
    margin = np.minimum.reduce([x - minx, maxx - x, y - miny, maxy - y])
    cells = x.size
    found = []
    beyond = int((distance[mask] > margin).sum())
    if beyond:
        found.append(
            issue(
                "edge_distance",
                f"{label}: en el {100 * beyond / cells:.1f} % de las celdas la distancia supera el margen hasta el "
                "borde de los datos; podría haber un elemento más cercano fuera del área cargada.",
            )
        )
    short = int((margin < radius_m).sum())
    if short:
        found.append(
            issue(
                "edge_density",
                f"{label}: en el {100 * short / cells:.1f} % de las celdas la ventana de densidad sale del área "
                "con datos; la densidad puede estar subestimada.",
            )
        )
    return found


def statistics(values: np.ndarray) -> dict:
    valid = values[values != NODATA]
    if not valid.size:
        raise ValidationFailure("no_data_in_perimeter", "La variable no tiene celdas con datos.")
    p2, p50, p98 = np.percentile(valid, [2, 50, 98])
    return {
        "valid_cells": int(valid.size),
        "min": round(float(valid.min()), 4),
        "p2": round(float(p2), 4),
        "median": round(float(p50), 4),
        "mean": round(float(valid.mean()), 4),
        "p98": round(float(p98), 4),
        "max": round(float(valid.max()), 4),
    }


def write_variable(spec: GridSpec, values: np.ndarray, destination: Path, tags: dict) -> None:
    with rasterio.open(
        destination,
        "w",
        driver="GTiff",
        width=spec.width,
        height=spec.height,
        count=1,
        dtype="float32",
        crs=spec.crs,
        transform=spec.transform,
        nodata=NODATA,
        compress="deflate",
        predictor=3,
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as dataset:
        dataset.write(values, 1)
        dataset.update_tags(**tags)


# Variables cuya escala de color empieza en el percentil 2 (pueden ser negativas o no partir de cero).
STRETCH_FROM_P2 = {"elevacion", "ndvi", "ndbi", "twi"}


def _to_wgs84(spec: GridSpec, values: np.ndarray, nodata: float, max_size: int):
    """Lleva la cuadrícula a WGS 84 sin mezclar valores. Devuelve (matriz, [oeste, sur, este, norte])."""
    west, south, east, north = transform_bounds(spec.crs, "EPSG:4326", *spec.bounds, densify_pts=21)
    step = max(east - west, north - south) / min(max_size, max(spec.width, spec.height))
    width, height = max(1, round((east - west) / step)), max(1, round((north - south) / step))
    warped = np.full((height, width), nodata, dtype=values.dtype)
    reproject(
        values,
        warped,
        src_transform=spec.transform,
        src_crs=spec.crs,
        src_nodata=nodata,
        dst_transform=from_bounds(west, south, east, north, width, height),
        dst_crs="EPSG:4326",
        dst_nodata=nodata,
        resampling=Resampling.nearest,
    )
    return warped, [round(v, 8) for v in (west, south, east, north)]


def _write_png(rgba: np.ndarray, destination: Path) -> None:
    _, height, width = rgba.shape
    with warnings.catch_warnings():
        # El PNG no lleva georreferencia propia: su extensión se guarda en la base.
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(destination, "w", driver="PNG", width=width, height=height, count=4, dtype="uint8") as png:
            png.write(rgba)


def write_class_preview(spec: GridSpec, classes: np.ndarray, destination: Path, max_size: int = 900) -> dict:
    """PNG de las cinco clases (1 a 5; 0 sin dato), cada una con un color de la rampa."""
    warped, bounds = _to_wgs84(spec, classes, 0, max_size)
    palette = np.vstack([np.zeros(3, dtype="uint8"), CLASS_COLOURS])
    rgba = np.zeros((4, *warped.shape), dtype="uint8")
    rgba[:3] = palette[warped].transpose(2, 0, 1)
    rgba[3] = np.where(warped > 0, 255, 0)
    _write_png(rgba, destination)
    return {"bounds": bounds}


def write_preview(
    spec: GridSpec, values: np.ndarray, stats: dict, destination: Path, max_size: int = 900, from_p2: bool = False
) -> dict:
    """PNG coloreado en WGS 84 para superponer en el mapa. Devuelve extensión y escala usada."""
    warped, bounds = _to_wgs84(spec, values, NODATA, max_size)
    low = stats["p2"] if from_p2 else stats["min"]
    high = stats["p98"] if stats["p98"] > low else max(stats["max"], low + 1.0)
    valid = warped != NODATA
    scaled = np.clip((np.where(valid, warped, low) - low) / (high - low), 0, 1)
    stops = np.linspace(0, 1, len(RAMP))
    rgba = np.zeros((4, *warped.shape), dtype="uint8")
    for channel in range(3):
        rgba[channel] = np.interp(scaled, stops, RAMP[:, channel]).round().astype("uint8")
    rgba[3] = np.where(valid, 255, 0)
    _write_png(rgba, destination)
    return {
        "bounds": bounds,
        "scale": {
            "low": low,
            "high": high,
            "colors": RAMP_HEX,
            "clipped_above": bool(stats["max"] > high),
            "clipped_below": bool(stats["min"] < low),
        },
    }


def compute_source(spec: GridSpec, mask: np.ndarray, category: str, geometries, radius_m: float) -> tuple:
    """Las dos variables de una capa: [(código, nombre, unidad, matriz, parámetros)], avisos."""
    geometries = np.asarray(geometries, dtype=object)
    geometries = geometries[~(shapely.is_missing(geometries) | shapely.is_empty(geometries))]
    if not len(geometries):
        raise ValidationFailure("empty_layer", "La capa de entrada no tiene geometrías.")
    names = SOURCES[category]
    distance = distance_raster(spec, mask, geometries)
    density, area = density_raster(spec, mask, geometries, radius_m)
    variables = [
        (*names["distance"], "m", distance, {"method": "distancia euclidiana exacta desde el centro de la celda"}),
        (
            *names["density"],
            "km/km²",
            density,
            {
                "method": "longitud de líneas en ventana circular",
                "radius_m": radius_m,
                "window_area_km2": round(area / 1e6, 6),
                "segment_m": SEGMENT_M,
            },
        ),
    ]
    label = "Cauces" if category == "waterways" else "Vías"
    return variables, edge_warnings(spec, mask, geometries, distance, radius_m, label)
