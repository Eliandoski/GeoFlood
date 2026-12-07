import numpy as np
import pytest
import rasterio
from conftest import write_tif
from shapely.geometry import Polygon

from app.geo.common import ValidationFailure
from app.geo.grid import GridSpec, perimeter_mask
from app.geo.spectral import band_numbers, compute_indices
from app.geo.terrain import (
    MIN_TAN,
    NODATA,
    _pixel_size_m,
    compute_terrain,
    fill_depressions,
    flow_accumulation,
    slope_tangent,
)

SPEC = GridSpec(32617, 12.5, 649000.0, 106000.0, 651000.0, 108000.0, 160, 160)
MASK = perimeter_mask(SPEC, Polygon([(649500, 106500), (650500, 106500), (650500, 107500), (649500, 107500)]))


def drains_everywhere(filled):
    """Toda celda interior tiene al menos un vecino más bajo."""
    inner = filled[1:-1, 1:-1]
    lower = np.zeros_like(inner, dtype=bool)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr or dc:
                lower |= filled[1 + dr : filled.shape[0] - 1 + dr, 1 + dc : filled.shape[1] - 1 + dc] < inner
    return bool(lower.all())


def test_filling_removes_pits_and_flats_without_lowering():
    rng = np.random.default_rng(3)
    dem = rng.integers(0, 8, (60, 70)).astype("float64")  # muchas depresiones y zonas planas
    dem[20:30, 20:30] = -5
    filled = fill_depressions(dem)
    assert (filled >= dem - 1e-12).all()
    assert drains_everywhere(filled)
    # La depresión se eleva hasta su punto de desborde, no más allá.
    assert 0 <= filled[25, 25] <= 7.1


def test_a_surface_without_pits_is_left_untouched():
    y, x = np.mgrid[0:30, 0:40]
    dem = 100.0 - x - 0.1 * y
    assert np.allclose(fill_depressions(dem), dem)


def test_accumulation_on_a_tilted_plane_grows_downslope():
    _, x = np.mgrid[0:41, 0:30]
    dem = 100.0 - x.astype("float64")
    accumulated, _ = flow_accumulation(dem, 30)
    # En la franja central, lejos de los bordes laterales, cada columna recibe una celda más.
    centre = accumulated[20, :12]
    assert np.allclose(centre, np.arange(1, 13), rtol=0.02)


def test_all_water_leaves_through_the_outlets_and_valleys_concentrate_it():
    y, x = np.mgrid[0:41, 0:41]
    dem = np.abs(x - 20) * 2.0 + (40 - y) * 0.5  # valle en V que baja hacia el sur
    accumulated, _ = flow_accumulation(fill_depressions(dem), 30)
    assert accumulated[35, 20] > 20 * accumulated[35, 5]
    assert np.argmax(accumulated[35]) == 20
    # Conservación: lo que sale por las celdas sin vecino más bajo es el total de celdas.
    padded = np.pad(dem, 1, constant_values=np.inf)
    sinks = np.ones(dem.shape, bool)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr or dc:
                sinks &= ~(padded[1 + dr : 42 + dr, 1 + dc : 42 + dc] < dem)
    assert accumulated[sinks].sum() == pytest.approx(dem.size)


def test_nodata_is_an_outlet_and_marks_the_catchment_as_incomplete():
    y, x = np.mgrid[0:20, 0:20]
    dem = 50.0 - x - y * 0.01
    dem[:, 12:] = np.nan
    accumulated, from_edge = flow_accumulation(dem, 30)
    assert from_edge[:, :12].all()  # toda la franja recibe agua desde el borde superior o izquierdo
    assert (accumulated[:, :12] >= 1).all()


def test_slope_matches_an_inclined_plane():
    y, x = np.mgrid[0:20, 0:25]
    dem = 3.0 * x + 4.0 * y
    tangent = slope_tangent(dem.astype("float64"), 10)
    assert np.allclose(tangent[1:-1, 1:-1], 0.5)


def plane_dem(tmp_path, name="dem.tif", margin=1500.0):
    size = int((2000 + 2 * margin) / 30) + 1
    x = SPEC.xmin - margin + (np.arange(size) + 0.5) * 30
    values = np.tile(((653000 - x) * 0.05).astype("float32"), (size, 1))
    return write_tif(
        tmp_path / name, values, SPEC.xmin - margin, SPEC.ymax + margin, 30, crs="EPSG:32617", nodata=-32768
    )


def test_terrain_variables_on_a_plane_follow_the_formulas(tmp_path):
    variables, warnings = compute_terrain(plane_dem(tmp_path), SPEC, MASK, 30)
    values = {code: array for code, _, _, array, _ in variables}
    assert list(values) == ["elevacion", "pendiente", "twi", "spi"]
    for array in values.values():
        assert array.shape == SPEC.shape and (array[~MASK] == NODATA).all() and (array[MASK] != NODATA).all()
    assert np.allclose(values["pendiente"][MASK], np.degrees(np.arctan(0.05)), atol=0.01)
    columns = np.nonzero(MASK)[1]
    expected = (653000 - (SPEC.xmin + (columns + 0.5) * 12.5)) * 0.05
    assert np.allclose(values["elevacion"][MASK], expected, atol=0.2)
    # SPI / exp(TWI) = tan² β
    ratio = values["spi"][MASK] / np.exp(values["twi"][MASK])
    assert np.median(ratio) == pytest.approx(0.05**2, rel=0.05)
    # Todo el plano drena desde el borde del dato: debe avisarse.
    assert "edge_catchment" in {w["code"] for w in warnings}


def test_pixel_size_of_a_geographic_dem_is_measured_in_metres(tmp_path):
    coarse = write_tif(tmp_path / "gruesa.tif", np.ones((20, 20), "float32"), -79.7, 0.95, 0.001, crs="EPSG:4326")
    fine = write_tif(tmp_path / "fina.tif", np.ones((20, 20), "float32"), -79.7, 0.95, 0.000278, crs="EPSG:4326")
    metric = write_tif(tmp_path / "metros.tif", np.ones((20, 20), "float32"), 649000, 107000, 30, crs="EPSG:32617")
    with rasterio.open(coarse) as src:
        assert _pixel_size_m(src) == pytest.approx(111.3, abs=1.0)  # no se confunde con 0,001 m
    with rasterio.open(fine) as src:
        assert _pixel_size_m(src) == pytest.approx(30.9, abs=0.5)
    with rasterio.open(metric) as src:
        assert _pixel_size_m(src) == 30


def test_flat_ground_uses_the_minimum_slope(tmp_path):
    values = np.full((200, 200), 10, dtype="float32")
    path = write_tif(tmp_path / "plano.tif", values, 647000, 110000, 30, crs="EPSG:32617", nodata=-32768)
    variables, _ = compute_terrain(path, SPEC, MASK, 30)
    values = {code: array for code, _, _, array, _ in variables}
    assert np.isfinite(values["twi"][MASK]).all() and (values["spi"][MASK] == 0).all()
    assert values["twi"][MASK].min() >= np.log(30 / MIN_TAN) - 1e-3


def test_dem_that_misses_the_area_or_a_huge_window_are_rejected(tmp_path):
    far = write_tif(tmp_path / "lejos.tif", np.ones((50, 50), "float32"), 700000, 200000, 30, crs="EPSG:32617")
    with pytest.raises(ValidationFailure) as error:
        compute_terrain(far, SPEC, MASK, 30)
    assert error.value.code == "no_overlap"
    with pytest.raises(ValidationFailure) as error:
        compute_terrain(plane_dem(tmp_path), SPEC, MASK, 12.5, max_cells=1000)
    assert error.value.code == "hydrology_too_large"


def sentinel(tmp_path, descriptions=("B04", "B08", "B11"), hole=True):
    data = np.stack([np.full((250, 250), v, dtype="uint16") for v in (1000, 3000, 2000)])
    if hole:
        data[:, 100:130, 100:130] = 0
    path = write_tif(tmp_path / "s2.tif", data, 648900, 108100, 10, crs="EPSG:32617", nodata=0)
    with rasterio.open(path, "r+") as dataset:
        for index, name in enumerate(descriptions, start=1):
            dataset.set_band_description(index, name)
    return path


def test_indices_match_the_formulas_and_keep_nodata(tmp_path):
    variables, warnings = compute_indices(sentinel(tmp_path), SPEC, MASK, tmp_path)
    values = {code: array for code, _, _, array, _ in variables}
    for code, expected in (("ndvi", (3000 - 1000) / 4000), ("ndbi", (2000 - 3000) / 5000)):
        array = values[code]
        valid = array != NODATA
        assert np.allclose(array[valid], expected, atol=1e-5)
        assert not valid[~MASK].any() and 0 < (~valid[MASK]).sum() < MASK.sum() * 0.2
    assert [w["code"] for w in warnings] == ["image_coverage"]


def test_bands_are_identified_by_name_in_any_order(tmp_path):
    assert band_numbers(("B11", "b04", " B08 ")) == {"B04": 2, "B08": 3, "B11": 1}
    with pytest.raises(ValidationFailure) as error:
        compute_indices(sentinel(tmp_path, descriptions=()), SPEC, MASK, tmp_path)
    assert error.value.code == "missing_bands"
