"""RF-009 · Cinco clases de susceptibilidad con rupturas naturales (Jenks).

Se busca la partición en clases contiguas que minimiza la suma de desviaciones al cuadrado dentro de
cada clase (optimización de Fisher-Jenks, exacta por programación dinámica). Con muchas celdas, los
cortes se buscan entre los límites de 2 000 intervalos iguales del rango; las sumas de cada intervalo
usan los valores originales, así que la única aproximación es dónde puede caer un corte (0,05 % del rango).

Los cortes dependen de los valores de cada mapa: «alta» en un modelo no equivale a «alta» en otro.
"""

from pathlib import Path

import numpy as np
import rasterio

from .common import ValidationFailure
from .grid import GridSpec

CLASSES = ("Muy baja", "Baja", "Media", "Alta", "Muy alta")
MAX_BINS = 2000


def jenks_breaks(values: np.ndarray, classes: int = len(CLASSES), max_bins: int = MAX_BINS) -> tuple[list, float]:
    """Devuelve ([mínimo, corte 1, …, máximo], bondad de ajuste GVF entre 0 y 1).

    Cada corte es el mayor valor de su clase: la clase k reúne los valores en (corte k−1, corte k].
    """
    data = np.sort(np.asarray(values, dtype="float64").ravel())
    distinct = np.unique(data)
    if distinct.size < classes:
        raise ValidationFailure(
            "insufficient_values", f"Hay menos de {classes} valores distintos: no se pueden formar las clases."
        )
    if distinct.size <= max_bins:
        group = np.searchsorted(distinct, data)
    else:
        width = (data[-1] - data[0]) / max_bins
        group = np.minimum(((data - data[0]) / width).astype("int64"), max_bins - 1)
        group = np.unique(group, return_inverse=True)[1].reshape(-1)
    bins = int(group[-1]) + 1
    if bins < classes:
        raise ValidationFailure("insufficient_values", "Los valores están demasiado concentrados para cinco clases.")
    centred = data - data.mean()
    count = np.concatenate([[0], np.cumsum(np.bincount(group, minlength=bins))])
    first = np.concatenate([[0], np.cumsum(np.bincount(group, weights=centred, minlength=bins))])
    second = np.concatenate([[0], np.cumsum(np.bincount(group, weights=centred**2, minlength=bins))])
    upper = data[count[1:] - 1]  # mayor valor de cada intervalo

    def spread(start: np.ndarray, end: int) -> np.ndarray:
        """Suma de desviaciones al cuadrado de los intervalos [start, end)."""
        n = count[end] - count[start]
        total = first[end] - first[start]
        return np.maximum(second[end] - second[start] - total**2 / n, 0)

    cost = np.full((classes + 1, bins + 1), np.inf)
    choice = np.zeros((classes + 1, bins + 1), dtype="int64")
    cost[0, 0] = 0
    for k in range(1, classes + 1):
        for end in range(k, bins + 1):
            start = np.arange(k - 1, end)
            options = cost[k - 1, start] + spread(start, end)
            best = int(np.argmin(options))
            cost[k, end], choice[k, end] = options[best], start[best]
    edges, end = [], bins
    for k in range(classes, 0, -1):
        edges.append(float(upper[end - 1]))
        end = int(choice[k, end])
    total = float(second[-1] - first[-1] ** 2 / count[-1])
    fit = 1 - float(cost[classes, bins]) / total
    return [float(data[0]), *reversed(edges)], fit


def classify(values: np.ndarray, valid: np.ndarray, breaks: list) -> np.ndarray:
    """Ráster de clases 1 a 5; 0 donde no hay dato."""
    result = np.zeros(values.shape, dtype="uint8")
    inner = np.asarray(breaks[1:-1], dtype=values.dtype)
    result[valid] = np.searchsorted(inner, values[valid], side="left") + 1
    return result


def class_table(classes: np.ndarray, breaks: list, cell_area_m2: float) -> list[dict]:
    counts = np.bincount(classes.ravel(), minlength=len(CLASSES) + 1)[1:]
    total = int(counts.sum())
    return [
        {
            "class": number,
            "name": name,
            "from": round(breaks[number - 1], 6),
            "to": round(breaks[number], 6),
            "cells": int(cells),
            "area_km2": round(float(cells) * cell_area_m2 / 1e6, 4),
            "pct": round(100 * float(cells) / total, 2),
        }
        for number, (name, cells) in enumerate(zip(CLASSES, counts, strict=True), start=1)
    ]


def write_classes(spec: GridSpec, classes: np.ndarray, destination: Path, tags: dict) -> None:
    with rasterio.open(
        destination,
        "w",
        driver="GTiff",
        width=spec.width,
        height=spec.height,
        count=1,
        dtype="uint8",
        crs=spec.crs,
        transform=spec.transform,
        nodata=0,
        compress="deflate",
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as dataset:
        dataset.write(classes, 1)
        dataset.update_tags(**tags)
