"""RF-003 · Cuadrícula común de 12,5 m que cubre todo el perímetro urbano.

El origen se ajusta a múltiplos de 12,5 m en UTM, así dos versiones del perímetro comparten
la misma malla de celdas allí donde se superponen.
"""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.crs import CRS as RasterCRS
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import shape

from .common import GRID_EPSG, GRID_RESOLUTION_M, ValidationFailure, reproject_geometry


@dataclass(frozen=True)
class GridSpec:
    epsg: int
    resolution_m: float
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    width: int
    height: int

    @property
    def transform(self):
        return from_origin(self.xmin, self.ymax, self.resolution_m, self.resolution_m)

    @property
    def crs(self) -> RasterCRS:
        return RasterCRS.from_epsg(self.epsg)

    @property
    def shape(self) -> tuple:
        return (self.height, self.width)

    @property
    def bounds(self) -> tuple:
        return (self.xmin, self.ymin, self.xmax, self.ymax)

    @classmethod
    def from_record(cls, record: dict) -> "GridSpec":
        return cls(
            epsg=int(record["epsg"]),
            resolution_m=float(record["resolution_m"]),
            xmin=float(record["min_x"]),
            ymin=float(record["min_y"]),
            xmax=float(record["max_x"]),
            ymax=float(record["max_y"]),
            width=int(record["width"]),
            height=int(record["height"]),
        )

    def as_record(self) -> dict:
        return {
            "epsg": self.epsg,
            "resolution_m": self.resolution_m,
            "min_x": self.xmin,
            "min_y": self.ymin,
            "max_x": self.xmax,
            "max_y": self.ymax,
            "width": self.width,
            "height": self.height,
        }


def grid_for(
    perimeter, resolution: float = GRID_RESOLUTION_M, epsg: int = GRID_EPSG, max_cells: int = 25_000_000
) -> GridSpec:
    """Cuadrícula mínima, alineada a la resolución, que contiene el perímetro (en coordenadas de `epsg`)."""
    minx, miny, maxx, maxy = perimeter.bounds
    xmin = math.floor(minx / resolution) * resolution
    ymin = math.floor(miny / resolution) * resolution
    xmax = math.ceil(maxx / resolution) * resolution
    ymax = math.ceil(maxy / resolution) * resolution
    width = max(1, round((xmax - xmin) / resolution))
    height = max(1, round((ymax - ymin) / resolution))
    if width * height > max_cells:
        raise ValidationFailure(
            "grid_too_large", f"La cuadrícula tendría {width * height:,} celdas; el máximo es {max_cells:,}."
        )
    return GridSpec(epsg, resolution, xmin, ymin, xmax, ymax, width, height)


def perimeter_mask(spec: GridSpec, perimeter) -> np.ndarray:
    """Verdadero en toda celda que el perímetro toca (incluidas las del borde): cobertura completa."""
    return rasterize(
        [(perimeter, 1), (shapely.boundary(perimeter), 1)],
        out_shape=spec.shape,
        transform=spec.transform,
        fill=0,
        all_touched=True,
        dtype="uint8",
    ).astype(bool)


def perimeter_from_geojson(geometry: dict, epsg: int):
    return reproject_geometry(shape(geometry), 4326, epsg)


def write_mask(spec: GridSpec, mask: np.ndarray, destination: Path, tags: dict) -> None:
    """GeoTIFF con 1 dentro del perímetro y NoData (0) fuera."""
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
        dataset.write(mask.astype("uint8"), 1)
        dataset.update_tags(**tags)
