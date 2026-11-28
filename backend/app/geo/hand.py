"""HAND (altura sobre el drenaje más cercano). Variable de un **análisis declarado**.

No forma parte del cálculo habitual de variables. La definición se fijó antes de evaluarla
(docs/mejora-del-modelo.md, sección 7):

- mismo terreno, ventana, resolución y relleno de depresiones que TWI y SPI;
- drenaje: celdas con área aportante de 0,5 km² o más, y las salidas hacia el borde o un hueco sin dato;
- HAND: altura de la celda menos la de la celda de drenaje a la que llega bajando por la pendiente más
  pronunciada del terreno rellenado; nunca menor que cero.
"""

import math
from pathlib import Path

import numpy as np

from .grid import GridSpec
from .terrain import NEIGHBOURS, _to_grid, fill_depressions, flow_accumulation, working_dem

DRAINAGE_AREA_M2 = 500_000.0


def steepest_descent(filled: np.ndarray, cell: float) -> np.ndarray:
    """Índice (plano) del vecino por el que baja cada celda; ella misma si no tiene ninguno más bajo."""
    padded = np.pad(filled, 1, constant_values=np.nan)
    indices = np.arange(filled.size).reshape(filled.shape)
    padded_indices = np.pad(indices, 1, constant_values=-1)
    best = np.zeros(filled.shape)
    result = indices.copy()
    for dr, dc in NEIGHBOURS:
        window = (slice(1 + dr, padded.shape[0] - 1 + dr), slice(1 + dc, padded.shape[1] - 1 + dc))
        with np.errstate(invalid="ignore"):
            slope = (filled - padded[window]) / (cell * math.hypot(dr, dc))
            steeper = slope > best
        best[steeper] = slope[steeper]
        result[steeper] = padded_indices[window][steeper]
    return result.ravel()


def height_above_drainage(
    dem: np.ndarray, filled: np.ndarray, accumulated: np.ndarray, cell: float, min_area_m2: float = DRAINAGE_AREA_M2
) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (HAND en metros con NaN sin dato, celdas de drenaje)."""
    downstream = steepest_descent(filled, cell)
    own = np.arange(dem.size)
    channel = (accumulated.ravel() * cell**2 >= min_area_m2) & ~np.isnan(dem.ravel())
    drainage = channel | (downstream == own)
    # Cada celda apunta aguas abajo; las de drenaje, a sí mismas. Se salta de dos en dos hasta llegar.
    reached = np.where(drainage, own, downstream)
    while True:
        further = reached[reached]
        if np.array_equal(further, reached):
            break
        reached = further
    values = dem.ravel()
    hand = np.maximum(values - values[reached], 0)
    return hand.reshape(dem.shape), (drainage & ~np.isnan(values)).reshape(dem.shape)


def compute_hand(path: Path, spec: GridSpec, mask: np.ndarray, resolution: float = 30, max_cells: int = 2_500_000):
    """HAND sobre la cuadrícula común: (código, nombre, unidad, matriz, parámetros)."""
    dem, transform = working_dem(path, spec, resolution, max_cells)
    filled = fill_depressions(dem)
    accumulated, _ = flow_accumulation(filled, resolution)
    hand, drainage = height_above_drainage(dem, filled, accumulated, resolution)
    parameters = {
        "hydrology_resolution_m": resolution,
        "drainage_area_m2": DRAINAGE_AREA_M2,
        "flow_path": "pendiente más pronunciada sobre el terreno rellenado",
        "drainage_cells": int(drainage.sum()),
        "output_resampling": "bilinear",
    }
    return "hand", "Altura sobre el drenaje (HAND)", "m", _to_grid(spec, mask, hand, transform), parameters
