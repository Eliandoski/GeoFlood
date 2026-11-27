"""RF-001 y RF-003 · Inspección de GeoTIFF y alineación a la cuadrícula común conservando NoData."""

import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import MaskFlags, Resampling
from rasterio.errors import RasterioError, WindowError
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window, from_bounds

from .common import (
    TEST_TAG,
    ValidationFailure,
    crs_label,
    intersects_study_window,
    issue,
    require_identifiable_crs,
)
from .grid import GridSpec

TIFF_SIGNATURES = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")
FLOAT_NODATA = -9999.0
MAX_BANDS = 32

# Método de remuestreo por tipo de capa. «Más fina» = píxel de origen menor que la celda de 12,5 m.
# La validez (NoData) se traslada siempre con vecino más cercano.
RESAMPLING_POLICY = {
    # (tipo de valor, origen más fino que la cuadrícula): (método, motivo)
    ("continuous", True): (Resampling.average, "Promedio de los píxeles válidos que cubre cada celda."),
    ("continuous", False): (Resampling.bilinear, "Interpolación bilineal; no añade detalle al dato original."),
    ("categorical", True): (Resampling.mode, "Clase más frecuente dentro de la celda; no crea clases nuevas."),
    ("categorical", False): (Resampling.nearest, "Vecino más cercano; no crea clases nuevas."),
}
NODATA_RULE = (
    "Una celda es NoData si el píxel de origen bajo su centro es NoData, si queda fuera del archivo "
    "o fuera del perímetro."
)


def choose_resampling(value_type: str, source_resolution_m: float, target_resolution_m: float):
    finer = source_resolution_m < target_resolution_m * 0.9
    return RESAMPLING_POLICY[(value_type, finer)]


def _open(path: Path):
    with path.open("rb") as handle:
        if handle.read(4) not in TIFF_SIGNATURES:
            raise ValidationFailure("unsupported_format", "El archivo no es un GeoTIFF.")
    try:
        return rasterio.open(path, driver="GTiff")
    except RasterioError as exc:
        raise ValidationFailure("unreadable", "No se pudo abrir el GeoTIFF: está dañado o incompleto.") from exc


def _approx_resolution_m(src, bounds_wgs84) -> float:
    transform = src.transform
    x_size = math.hypot(transform.a, transform.d)
    y_size = math.hypot(transform.b, transform.e)
    if src.crs.is_geographic:
        latitude = math.radians((bounds_wgs84[1] + bounds_wgs84[3]) / 2)
        x_size *= 111_320 * math.cos(latitude)
        y_size *= 110_574
    else:
        factor = src.crs.linear_units_factor[1]
        x_size *= factor
        y_size *= factor
    return min(x_size, y_size)


def _number(value):
    """Número apto para JSON: NaN e infinitos se escriben como texto."""
    if value is None:
        return None
    value = float(value)
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    return value


def _chunks(src):
    step = 1024
    for row in range(0, src.height, step):
        yield Window(0, row, src.width, min(step, src.height - row))


def _band_statistics(src, band: int) -> dict:
    valid_count = 0
    nan_count = 0
    minimum, maximum = math.inf, -math.inf
    for window in _chunks(src):
        data = src.read(band, window=window)
        valid = src.read_masks(band, window=window) > 0
        if np.issubdtype(data.dtype, np.floating):
            finite = np.isfinite(data)
            nan_count += int((valid & ~finite).sum())
            valid &= finite
        values = data[valid]
        if values.size:
            valid_count += int(values.size)
            minimum = min(minimum, float(values.min()))
            maximum = max(maximum, float(values.max()))
    total = src.width * src.height
    return {
        "band": band,
        "valid_pixels": valid_count,
        "nodata_pixels": total - valid_count,
        "valid_pct": round(100 * valid_count / total, 4),
        "min": minimum if valid_count else None,
        "max": maximum if valid_count else None,
        "undeclared_nan_pixels": nan_count,
    }


def inspect_raster(path: Path, max_samples: int = 250_000_000) -> dict:
    """Valida el GeoTIFF y devuelve sus metadatos originales (CRS, resolución, extensión y NoData)."""
    with _open(path) as src:
        crs = require_identifiable_crs(src.crs)
        if src.transform.is_identity or src.transform.determinant == 0:
            raise ValidationFailure(
                "not_georeferenced", "El GeoTIFF no tiene georreferenciación (transformación afín)."
            )
        if not 1 <= src.count <= MAX_BANDS:
            raise ValidationFailure(
                "band_count", f"El archivo tiene {src.count} bandas; se admiten de 1 a {MAX_BANDS}."
            )
        if src.width * src.height * src.count > max_samples:
            raise ValidationFailure(
                "raster_too_large",
                f"El ráster tiene {src.width * src.height * src.count:,} valores; el máximo es {max_samples:,}. "
                "Recórtalo al área de estudio.",
            )
        if any(np.issubdtype(np.dtype(d), np.complexfloating) for d in src.dtypes):
            raise ValidationFailure("data_type", "No se admiten datos complejos.")
        try:
            bounds_wgs84 = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
        except Exception as exc:
            raise ValidationFailure("reprojection_failed", "No se pudo ubicar el ráster en WGS 84.") from exc
        if not all(math.isfinite(v) for v in bounds_wgs84) or not intersects_study_window(bounds_wgs84):
            raise ValidationFailure(
                "outside_area", "El ráster no cubre el entorno de la ciudad de Esmeraldas. Revisa el archivo y su CRS."
            )
        try:
            statistics = [_band_statistics(src, band) for band in src.indexes]
        except RasterioError as exc:
            raise ValidationFailure("unreadable", "El GeoTIFF tiene bloques dañados o está truncado.") from exc
        if all(s["valid_pixels"] == 0 for s in statistics):
            raise ValidationFailure("no_valid_data", "Todos los píxeles son NoData.")

        warnings = []
        declared = [v is not None for v in src.nodatavals]
        has_mask = any(MaskFlags.all_valid not in flags for flags in src.mask_flag_enums)
        if not any(declared) and not has_mask:
            warnings.append(
                issue("nodata_undeclared", "El archivo no declara NoData: se consideran con dato todos sus píxeles.")
            )
        if any(s["undeclared_nan_pixels"] for s in statistics):
            warnings.append(issue("nan_as_nodata", "Hay valores NaN no declarados como NoData; se tratan como NoData."))

        resolution_m = _approx_resolution_m(src, bounds_wgs84)
        tags = {key.upper(): value for key, value in src.tags().items()}
        metadata = {
            "driver": src.driver,
            "width": src.width,
            "height": src.height,
            "bands": src.count,
            "dtype": list(src.dtypes),
            "crs": crs_label(crs),
            "resolution": [math.hypot(src.transform.a, src.transform.d), math.hypot(src.transform.b, src.transform.e)],
            "resolution_units": "grados" if src.crs.is_geographic else src.crs.linear_units,
            "approx_resolution_m": round(resolution_m, 4),
            "transform": list(src.transform)[:6],
            "bounds_original": list(src.bounds),
            "nodata": [_number(v) for v in src.nodatavals],
            "mask_flags": [[flag.name for flag in flags] for flags in src.mask_flag_enums],
            "band_descriptions": list(src.descriptions),
            "band_statistics": statistics,
            "compression": src.compression.value if src.compression else None,
        }
        return {
            "metadata": metadata,
            "crs_original": metadata["crs"],
            "extent_wgs84": [round(v, 8) for v in bounds_wgs84],
            "is_test_material": str(tags.get(TEST_TAG, "")).lower() in ("true", "1", "si", "sí"),
            "warnings": warnings,
        }


def _source_window(src, spec: GridSpec, pad: int) -> Window:
    """Porción del archivo que cubre la cuadrícula, con margen para el remuestreo."""
    full = Window(0, 0, src.width, src.height)
    if src.transform.b != 0 or src.transform.d != 0:
        return full
    bounds = transform_bounds(spec.crs, src.crs, *spec.bounds, densify_pts=21)
    window = from_bounds(*bounds, transform=src.transform)
    column = math.floor(window.col_off) - pad
    row = math.floor(window.row_off) - pad
    grown = Window(column, row, math.ceil(window.width) + 2 * pad + 1, math.ceil(window.height) + 2 * pad + 1)
    try:
        return grown.intersection(full)
    except WindowError as exc:
        raise ValidationFailure("no_overlap", "El ráster no se superpone con la cuadrícula del perímetro.") from exc


def _categorical_nodata(src, window, bands) -> tuple:
    """Elige un tipo y un valor NoData que no choquen con ninguna clase presente."""
    dtype = np.dtype(src.dtypes[0])
    if not np.issubdtype(dtype, np.integer):
        raise ValidationFailure("data_type", "Una capa categórica debe tener valores enteros.")
    present = set()
    for band in bands:
        data = src.read(band, window=window)
        valid = src.read_masks(band, window=window) > 0
        present.update(np.unique(data[valid]).tolist())
    info = np.iinfo(dtype)
    candidates = [src.nodata, info.max, info.min]
    for value in candidates:
        if (
            value is not None
            and info.min <= value <= info.max
            and float(value).is_integer()
            and int(value) not in present
        ):
            return dtype, int(value)
    wider = np.dtype("int32") if dtype.itemsize <= 2 else np.dtype("int64")
    return wider, int(np.iinfo(wider).min)


def normalize_raster(
    source: Path, destination: Path, spec: GridSpec, mask: np.ndarray, value_type: str, tags: dict
) -> dict:
    """Reproyecta y alinea cada banda a la cuadrícula. Devuelve cobertura y método usado."""
    with _open(source) as src:
        bounds_wgs84 = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
        source_resolution = _approx_resolution_m(src, bounds_wgs84)
        method, reason = choose_resampling(value_type, source_resolution, spec.resolution_m)
        pad = max(4, math.ceil(spec.resolution_m / max(source_resolution, 0.01)) + 2)
        window = _source_window(src, spec, pad)
        window_transform = src.window_transform(window)
        bands = list(src.indexes)

        categorical = value_type == "categorical"
        if categorical:
            out_dtype, nodata = _categorical_nodata(src, window, bands)
        else:
            out_dtype, nodata = np.dtype("float32"), FLOAT_NODATA

        profile = {
            "driver": "GTiff",
            "width": spec.width,
            "height": spec.height,
            "count": len(bands),
            "dtype": out_dtype.name,
            "crs": spec.crs,
            "transform": spec.transform,
            "nodata": nodata,
            "compress": "deflate",
            "predictor": 2 if categorical else 3,
            "tiled": True,
            "blockxsize": 256,
            "blockysize": 256,
            "BIGTIFF": "IF_SAFER",
        }
        cells_inside = int(mask.sum())
        complete = mask.copy()
        band_report = []
        common = {
            "src_transform": window_transform,
            "src_crs": src.crs,
            "dst_transform": spec.transform,
            "dst_crs": spec.crs,
        }

        with rasterio.open(destination, "w", **profile) as dst:
            for band in bands:
                data = src.read(band, window=window)
                valid = src.read_masks(band, window=window) > 0
                if np.issubdtype(data.dtype, np.floating):
                    valid &= np.isfinite(data)

                if categorical:
                    working = np.where(valid, data.astype(out_dtype), out_dtype.type(nodata))
                    output = np.full(spec.shape, nodata, dtype=out_dtype)
                    reproject(working, output, src_nodata=nodata, dst_nodata=nodata, resampling=method, **common)
                else:
                    working = np.where(valid, data.astype("float32"), np.float32("nan"))
                    output = np.full(spec.shape, np.nan, dtype="float32")
                    reproject(working, output, src_nodata=np.nan, dst_nodata=np.nan, resampling=method, **common)

                # 1 = con dato, 2 = sin dato; 0 queda para «fuera del archivo».
                validity = np.zeros(spec.shape, dtype="uint8")
                reproject(
                    np.where(valid, 1, 2).astype("uint8"),
                    validity,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                    **common,
                )
                usable = (validity == 1) & mask
                if categorical:
                    usable &= output != nodata
                else:
                    usable &= np.isfinite(output)
                    # Un dato real igual al centinela se confundiría con NoData.
                    if np.any(output[usable] == nodata):
                        raise ValidationFailure("nodata_conflict", f"La banda {band} usa el valor reservado {nodata}.")
                output[~usable] = nodata
                dst.write(output, band)
                if src.descriptions[band - 1]:
                    dst.set_band_description(band, src.descriptions[band - 1])
                complete &= usable
                band_report.append({"band": band, "coverage_pct": round(100 * int(usable.sum()) / cells_inside, 2)})

            coverage = round(100 * int(complete.sum()) / cells_inside, 2)
            if all(b["coverage_pct"] == 0 for b in band_report):
                raise ValidationFailure(
                    "no_data_in_perimeter", "Dentro del perímetro no queda ninguna celda con datos."
                )
            dst.update_tags(
                **tags,
                GEOFLOOD_RESAMPLING=method.name,
                GEOFLOOD_VALIDITY_RESAMPLING="nearest",
                GEOFLOOD_NODATA_RULE=NODATA_RULE,
            )

    return {
        "coverage_pct": coverage,
        "processing": {
            "resampling": method.name,
            "resampling_reason": reason,
            "validity_resampling": "nearest",
            "nodata_rule": NODATA_RULE,
            "value_type": value_type,
            "source_resolution_m": round(source_resolution, 4),
            "target_resolution_m": spec.resolution_m,
            "output_dtype": out_dtype.name,
            "output_nodata": nodata,
            "bands": band_report,
        },
    }
