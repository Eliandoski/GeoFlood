"""Variables del artículo que el sistema no usaba (docs/mejora-del-modelo.md, sección 13).

Orientación (seno y coseno), curvatura plana y de perfil (Zevenbergen-Thorne sobre el mismo terreno de 30 m
que la pendiente), distancia a la costa de OpenStreetMap y NDWI de la escena Sentinel-2 del NDVI. Quedan en
`datos/pugs_2026-12-02/variables_articulo/`. Desde la raíz del repositorio:

    python scripts/analisis/variables_articulo.py
"""

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from rasterio.windows import from_bounds
from scipy.spatial import cKDTree

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from app.geo.grid import GridSpec  # noqa: E402
from app.geo.terrain import working_dem  # noqa: E402

DATA = REPO / "datos"
OUT = DATA / "pugs_2026-12-02" / "variables_articulo"
SCENE = "https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/17/N/PB/2026/5"
B03_URL = f"{SCENE}/S2C_T17NPB_20260503T155220_L2A/B03.tif"
BOA_OFFSET = 1000.0  # la escena trae el desplazamiento de la línea de proceso 05.12
NODATA = -9999.0


def grid() -> tuple[GridSpec, np.ndarray]:
    with rasterio.open(DATA / "pugs_2026-12-02" / "modelo" / "probabilidad.tif") as src:
        valid = src.read(1) != src.nodata
        left, top = src.transform * (0, 0)
        spec = GridSpec(
            32617,
            12.5,
            left,
            top - src.height * 12.5,
            left + src.width * 12.5,
            top,
            src.width,
            src.height,
        )
    return spec, valid


def to_grid(spec, values, transform, crs, resampling=Resampling.bilinear) -> np.ndarray:
    result = np.full(spec.shape, np.nan, dtype="float32")
    reproject(
        values.astype("float32"),
        result,
        src_transform=transform,
        src_crs=crs,
        src_nodata=np.nan,
        dst_transform=spec.transform,
        dst_crs=spec.crs,
        dst_nodata=np.nan,
        resampling=resampling,
    )
    return result


def shape_of_terrain(dem: np.ndarray, cell: float) -> dict:
    """Orientación y curvaturas de Zevenbergen y Thorne; un vecino sin dato toma el valor central."""
    padded = np.pad(dem, 1, mode="edge")

    def at(dr, dc):
        value = padded[1 + dr : padded.shape[0] - 1 + dr, 1 + dc : padded.shape[1] - 1 + dc]
        return np.where(np.isnan(value), dem, value)

    z1, z2, z3 = at(-1, -1), at(-1, 0), at(-1, 1)
    z4, z6 = at(0, -1), at(0, 1)
    z7, z8, z9 = at(1, -1), at(1, 0), at(1, 1)
    d = ((z4 + z6) / 2 - dem) / cell**2
    e = ((z2 + z8) / 2 - dem) / cell**2
    f = (-z1 + z3 + z7 - z9) / (4 * cell**2)
    g = (z6 - z4) / (2 * cell)
    h = (z2 - z8) / (2 * cell)
    steep = g**2 + h**2
    flat = steep < 1e-12
    safe = np.where(flat, 1.0, steep)
    profile = np.where(flat, 0.0, -2 * (d * g**2 + e * h**2 + f * g * h) / safe)
    plan = np.where(flat, 0.0, 2 * (d * h**2 + e * g**2 - f * g * h) / safe)
    length = np.sqrt(safe)
    # Dirección cuesta abajo: seno hacia el este y coseno hacia el norte; en llano, 0 y 0.
    layers = {
        "orient_sen": np.where(flat, 0.0, -g / length),
        "orient_cos": np.where(flat, 0.0, -h / length),
        "curv_plana": plan,
        "curv_perfil": profile,
    }
    for values in layers.values():
        values[np.isnan(dem)] = np.nan
    return layers


def write(spec, name, values) -> None:
    out = np.where(np.isfinite(values), values, NODATA).astype("float32")
    profile = dict(driver="GTiff", width=spec.width, height=spec.height, count=1, dtype="float32")
    profile |= dict(crs=spec.crs, transform=spec.transform, nodata=NODATA, compress="deflate")
    with rasterio.open(OUT / f"{name}.tif", "w", **profile) as dst:
        dst.write(out, 1)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    spec, valid = grid()
    dem_path = max((DATA / "elevacion").glob("ALOS_PALSAR_*.tif"))
    dem, transform = working_dem(dem_path, spec, 30.0, 2_500_000)
    layers = {k: to_grid(spec, v, transform, spec.crs) for k, v in shape_of_terrain(dem, 30.0).items()}

    coast = gpd.read_file(max((DATA / "openstreetmap").glob("costa_osm_*.geojson"))).to_crs(spec.epsg)
    points = []
    for line in coast.geometry:
        for step in np.arange(0, line.length, 5.0):
            point = line.interpolate(step)
            points.append((point.x, point.y))
    rows, cols = np.indices(spec.shape)
    x, y = rasterio.transform.xy(spec.transform, rows.ravel(), cols.ravel(), offset="center")
    distance = cKDTree(points).query(np.column_stack([x, y]))[0]
    layers["dist_costa"] = distance.reshape(spec.shape).astype("float32")

    b08_path = max((DATA / "sentinel2").glob("*/bandas_originales/B08.tif"))
    with rasterio.open(b08_path) as src:
        nir, nir_transform, crs = src.read(1).astype("float64"), src.transform, src.crs
        bounds = src.bounds
    with rasterio.open(B03_URL) as src:
        window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
        green = src.read(1, window=window).astype("float64")
    green = np.where(green > 0, green - BOA_OFFSET, np.nan)
    nir = np.where(nir > 0, nir - BOA_OFFSET, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        ndwi = np.clip(np.where(green + nir != 0, (green - nir) / (green + nir), np.nan), -1, 1)
    layers["ndwi"] = to_grid(spec, ndwi, nir_transform, crs)

    for name, values in layers.items():
        write(spec, name, values)
        seen = values[valid]
        finite = seen[np.isfinite(seen)]
        print(
            f"{name}: {100 * finite.size / seen.size:.1f} % de las celdas válidas; "
            f"mín {finite.min():.4g}, mediana {np.median(finite):.4g}, máx {finite.max():.4g}"
        )


if __name__ == "__main__":
    main()
