"""RF-005 · Variables del terreno: elevación, pendiente, TWI y SPI a partir del modelo de elevación.

El análisis hidrológico se hace sobre el archivo **original**, en una ventana más amplia que el
perímetro y a una resolución propia (30 m por defecto, la del dato de origen habitual), y el
resultado se lleva a la cuadrícula común de 12,5 m.

1. Relleno de depresiones por inundación prioritaria con pendiente mínima (Barnes et al., 2014).
2. Dirección de flujo múltiple: reparto entre vecinos más bajos según pendiente^1,1 (Freeman, 1991).
3. Área de captación específica `a` = área acumulada / ancho de celda.
4. TWI = ln(a / máx(tan β, 0,001)); SPI = a · tan β. β es la pendiente (Horn) del terreno sin rellenar.
"""

import heapq
import math
from collections import deque
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds

from .common import ValidationFailure, issue
from .grid import GridSpec

NODATA = -9999.0
MARGIN_M = 10_000.0
MIN_TAN = 0.001
EPSILON_M = 1e-4
FLOW_EXPONENT = 1.1
# (filas, columnas) de los ocho vecinos
NEIGHBOURS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def _pixel_size_m(src) -> float:
    """Tamaño del píxel de origen en metros; en grados se convierte con la latitud del centro."""
    size = abs(src.transform.a)
    if src.crs is not None and src.crs.is_geographic:
        latitude = math.radians((src.bounds.bottom + src.bounds.top) / 2)
        return size * 111_320 * math.cos(latitude)
    factor = src.crs.linear_units_factor[1] if src.crs is not None else 1.0
    return size * factor


def working_dem(path: Path, spec: GridSpec, resolution: float, max_cells: int):
    """Elevación en la ventana de análisis (NaN = sin dato) y su transformación."""
    with rasterio.open(path, driver="GTiff") as src:
        extent = transform_bounds(src.crs, spec.crs, *src.bounds, densify_pts=21)
        xmin = max(spec.xmin - MARGIN_M, extent[0])
        ymin = max(spec.ymin - MARGIN_M, extent[1])
        xmax = min(spec.xmax + MARGIN_M, extent[2])
        ymax = min(spec.ymax + MARGIN_M, extent[3])
        xmin, ymin = (math.floor(v / resolution) * resolution for v in (xmin, ymin))
        width = math.ceil((xmax - xmin) / resolution)
        height = math.ceil((ymax - ymin) / resolution)
        if width < 10 or height < 10:
            raise ValidationFailure("no_overlap", "El modelo de elevación no cubre la zona del perímetro.")
        if width * height > max_cells:
            raise ValidationFailure(
                "hydrology_too_large",
                f"El análisis tendría {width * height:,} celdas (máximo {max_cells:,}). Usa una resolución más gruesa.",
            )
        transform = from_origin(xmin, ymin + height * resolution, resolution, resolution)
        bounds = transform_bounds(spec.crs, src.crs, xmin, ymin, xmin + width * resolution, ymin + height * resolution)
        window = from_bounds(*bounds, transform=src.transform).round_offsets(op="floor").round_lengths(op="ceil")
        window = Window(window.col_off - 4, window.row_off - 4, window.width + 8, window.height + 8)
        window = window.intersection(Window(0, 0, src.width, src.height))
        data = src.read(1, window=window).astype("float32")
        valid = src.read_masks(1, window=window) > 0
        data[~valid] = np.nan
        result = np.full((height, width), np.nan, dtype="float32")
        method = Resampling.average if _pixel_size_m(src) < resolution * 0.9 else Resampling.bilinear
        reproject(
            data,
            result,
            src_transform=src.window_transform(window),
            src_crs=src.crs,
            src_nodata=np.nan,
            dst_transform=transform,
            dst_crs=spec.crs,
            dst_nodata=np.nan,
            resampling=method,
        )
    return result.astype("float64"), transform


def fill_depressions(dem: np.ndarray) -> np.ndarray:
    """Eleva las depresiones lo justo para que toda celda tenga salida hacia un borde o un hueco sin dato."""
    padded = np.pad(dem, 1, constant_values=np.nan)
    height, width = padded.shape
    missing = np.isnan(padded)
    # Semillas: celdas con dato que tocan un hueco o el borde.
    touches = np.zeros_like(missing)
    for dr, dc in NEIGHBOURS:
        touches |= np.roll(missing, (dr, dc), axis=(0, 1))
    seeds = np.flatnonzero(~missing & touches)
    values = padded.ravel().tolist()
    done = bytearray(missing.ravel().astype("uint8").tobytes())
    for index in seeds:
        done[index] = 1
    queue = [(values[i], i) for i in seeds.tolist()]
    heapq.heapify(queue)
    flat: deque = deque()
    offsets = [dr * width + dc for dr, dc in NEIGHBOURS]
    while queue or flat:
        current = flat.popleft() if flat else heapq.heappop(queue)[1]
        level = values[current] + EPSILON_M
        for offset in offsets:
            neighbour = current + offset
            if done[neighbour]:
                continue
            done[neighbour] = 1
            if values[neighbour] <= level:
                values[neighbour] = level
                flat.append(neighbour)
            else:
                heapq.heappush(queue, (values[neighbour], neighbour))
    return np.array(values, dtype="float64").reshape(height, width)[1:-1, 1:-1]


def flow_accumulation(filled: np.ndarray, cell: float):
    """Celdas acumuladas por celda y si su cuenca llega al borde del dato (posible subestimación)."""
    padded = np.pad(filled, 1, constant_values=np.nan)
    height, width = padded.shape
    valid = ~np.isnan(padded)
    weights = np.zeros((8, height, width), dtype="float32")
    boundary = np.zeros_like(valid)
    for k, (dr, dc) in enumerate(NEIGHBOURS):
        neighbour = np.roll(padded, (-dr, -dc), axis=(0, 1))
        boundary |= valid & np.isnan(neighbour)
        with np.errstate(invalid="ignore"):
            slope = (padded - neighbour) / (cell * math.hypot(dr, dc))
            down = valid & (slope > 0)
        weights[k][down] = np.power(slope[down], FLOW_EXPONENT)
    total = weights.sum(axis=0)
    np.divide(weights, total, out=weights, where=total > 0)
    weights = weights.reshape(8, -1)
    offsets = [dr * width + dc for dr, dc in NEIGHBOURS]

    pending = np.zeros(height * width, dtype="int16")
    for k, offset in enumerate(offsets):
        sources = np.flatnonzero(weights[k] > 0)
        np.add.at(pending, sources + offset, 1)
    accumulated = valid.ravel().astype("float64")
    from_edge = boundary.ravel().astype("uint8")
    frontier = np.flatnonzero(valid.ravel() & (pending == 0))
    # Orden topológico por oleadas: una celda se procesa cuando ya recibió todo lo de aguas arriba.
    while frontier.size:
        reached = []
        for k, offset in enumerate(offsets):
            share = weights[k][frontier]
            sources = frontier[share > 0]
            if not sources.size:
                continue
            targets = sources + offset
            np.add.at(accumulated, targets, accumulated[sources] * share[share > 0])
            np.maximum.at(from_edge, targets, from_edge[sources])
            np.subtract.at(pending, targets, 1)
            reached.append(targets)
        if not reached:
            break
        candidates = np.unique(np.concatenate(reached))
        frontier = candidates[pending[candidates] == 0]
    shape = (height, width)
    return accumulated.reshape(shape)[1:-1, 1:-1], from_edge.reshape(shape)[1:-1, 1:-1].astype(bool)


def slope_tangent(dem: np.ndarray, cell: float) -> np.ndarray:
    """tan β por el método de Horn; un vecino sin dato toma el valor de la celda central."""
    padded = np.pad(dem, 1, mode="edge")

    def at(dr, dc):
        value = padded[1 + dr : padded.shape[0] - 1 + dr, 1 + dc : padded.shape[1] - 1 + dc]
        return np.where(np.isnan(value), dem, value)

    a, b, c = at(-1, -1), at(-1, 0), at(-1, 1)
    d, f = at(0, -1), at(0, 1)
    g, h, i = at(1, -1), at(1, 0), at(1, 1)
    dx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cell)
    dy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * cell)
    return np.hypot(dx, dy)


def _to_grid(spec: GridSpec, mask, values, transform, resampling=Resampling.bilinear) -> np.ndarray:
    result = np.full(spec.shape, np.nan, dtype="float32")
    reproject(
        values.astype("float32"),
        result,
        src_transform=transform,
        src_crs=spec.crs,
        src_nodata=np.nan,
        dst_transform=spec.transform,
        dst_crs=spec.crs,
        dst_nodata=np.nan,
        resampling=resampling,
    )
    result[~mask | ~np.isfinite(result)] = NODATA
    return result


def compute_terrain(path: Path, spec: GridSpec, mask: np.ndarray, resolution: float, max_cells: int = 2_500_000):
    """Devuelve [(código, nombre, unidad, matriz, parámetros)], avisos."""
    dem, transform = working_dem(path, spec, resolution, max_cells)
    if not np.isfinite(dem).any():
        raise ValidationFailure("no_valid_data", "El modelo de elevación no tiene datos en la zona.")
    filled = fill_depressions(dem)
    accumulated, from_edge = flow_accumulation(filled, resolution)
    tangent = slope_tangent(dem, resolution)
    area = accumulated * resolution  # área de captación específica (m² por metro de contorno)
    with np.errstate(invalid="ignore"):
        twi = np.log(area / np.maximum(tangent, MIN_TAN))
        spi = area * tangent
    twi[np.isnan(dem)] = spi[np.isnan(dem)] = np.nan
    degrees = np.degrees(np.arctan(tangent))

    elevation = _to_grid(spec, mask, dem, transform)
    layers = {
        "pendiente": _to_grid(spec, mask, degrees, transform),
        "twi": _to_grid(spec, mask, twi, transform),
        "spi": _to_grid(spec, mask, spi, transform),
    }
    edge = np.zeros(spec.shape, dtype="float32")
    reproject(
        from_edge.astype("float32"),
        edge,
        src_transform=transform,
        src_crs=spec.crs,
        dst_transform=spec.transform,
        dst_crs=spec.crs,
        resampling=Resampling.nearest,
    )

    cells = int(mask.sum())
    warnings = []
    covered = int((elevation[mask] != NODATA).sum())
    if covered < cells:
        warnings.append(
            issue(
                "dem_coverage", f"Elevación con datos en el {100 * covered / cells:.1f} % de las celdas del perímetro."
            )
        )
    contaminated = 100 * float((edge[mask] > 0.5).sum()) / cells
    if contaminated >= 0.05:
        warnings.append(
            issue(
                "edge_catchment",
                f"En el {contaminated:.1f} % de las celdas la cuenca aportante llega al borde del modelo de elevación: "
                "allí TWI y SPI pueden estar subestimados (por ejemplo, en ríos que vienen de fuera).",
            )
        )
    base = {
        "hydrology_resolution_m": resolution,
        "window_cells": int(dem.size),
        "output_resampling": "bilinear",
    }
    flow = base | {
        "depressions": "inundación prioritaria con pendiente mínima",
        "flow_direction": f"múltiple, pendiente^{FLOW_EXPONENT}",
        "min_tan_slope": MIN_TAN,
        "cells_raised": int(np.nansum(filled - dem > 0.01)),
        "edge_catchment_pct": round(contaminated, 2),
    }
    return [
        ("elevacion", "Elevación", "m", elevation, base | {"method": "modelo de elevación a la ventana de análisis"}),
        ("pendiente", "Pendiente", "grados", layers["pendiente"], base | {"method": "Horn, ventana 3×3"}),
        (
            "twi",
            "Índice topográfico de humedad (TWI)",
            "adimensional",
            layers["twi"],
            flow | {"method": "ln(a / tan β)"},
        ),
        ("spi", "Índice de potencia de corriente (SPI)", "m", layers["spi"], flow | {"method": "a · tan β"}),
    ], warnings
