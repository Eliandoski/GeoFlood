import numpy as np
import pytest
import rasterio
import shapely
from conftest import SAMPLES, SQUARE, write_tif
from rasterio.enums import Resampling
from shapely.geometry import Point, Polygon

from app.geo.common import ValidationFailure, reproject_geometry
from app.geo.grid import grid_for, perimeter_mask
from app.geo.raster import choose_resampling, inspect_raster, normalize_raster


@pytest.fixture(scope="module")
def perimeter():
    return reproject_geometry(Polygon(SQUARE), 4326, 32617)


@pytest.fixture(scope="module")
def grid(perimeter):
    spec = grid_for(perimeter)
    return spec, perimeter_mask(spec, perimeter)


def test_grid_is_12_5_m_aligned_and_covers_the_whole_perimeter(perimeter, grid):
    spec, mask = grid
    assert spec.resolution_m == 12.5 and spec.epsg == 32617
    for value in spec.bounds:
        assert value % 12.5 == 0
    assert spec.width * 12.5 == spec.xmax - spec.xmin
    assert shapely.box(*spec.bounds).covers(perimeter)
    # Cualquier punto del perímetro, también sobre el borde, cae en una celda de la máscara.
    boundary = perimeter.exterior
    points = [boundary.interpolate(i / 2000, normalized=True) for i in range(2000)]
    rng = np.random.default_rng(7)
    minx, miny, maxx, maxy = perimeter.bounds
    inside = [Point(x, y) for x, y in zip(rng.uniform(minx, maxx, 3000), rng.uniform(miny, maxy, 3000), strict=True)]
    for point in points + [p for p in inside if perimeter.contains(p)]:
        column, row = ~spec.transform * (point.x, point.y)
        row, column = min(int(row), spec.height - 1), min(int(column), spec.width - 1)
        neighbourhood = mask[max(row - 1, 0) : row + 1, max(column - 1, 0) : column + 1]
        assert mask[row, column] or (point.distance(boundary) < 1e-6 and neighbourhood.any())


def test_grid_limit(perimeter):
    with pytest.raises(ValidationFailure) as error:
        grid_for(perimeter, max_cells=100)
    assert error.value.code == "grid_too_large"


def test_metadata_records_original_crs_resolution_extent_and_nodata():
    report = inspect_raster(SAMPLES / "PRUEBA_sintetica_elevacion.tif")
    meta = report["metadata"]
    assert meta["crs"] == "EPSG:4326"
    assert meta["resolution"] == pytest.approx([0.00027, 0.00027])
    assert meta["approx_resolution_m"] == pytest.approx(29.9, abs=0.3)
    assert meta["nodata"] == [-32768.0]
    assert meta["band_statistics"][0]["nodata_pixels"] > 0
    assert meta["band_statistics"][0]["min"] > -32768
    assert report["extent_wgs84"][0] == pytest.approx(-79.677)
    assert report["is_test_material"]


def _normalize(tmp_path, source, grid, value_type="continuous"):
    spec, mask = grid
    output = tmp_path / "salida.tif"
    report = normalize_raster(source, output, spec, mask, value_type, {"GEOFLOOD_GRID_ID": "g"})
    return output, report


def test_nodata_is_preserved_after_alignment(tmp_path, grid):
    spec, mask = grid
    data = np.full((100, 100), 10.0, dtype="float32")
    data[40:60, 40:60] = -32768.0  # hueco central
    source = write_tif(tmp_path / "dem.tif", data, -79.665, 0.975, 0.0003, nodata=-32768.0)
    output, report = _normalize(tmp_path, source, grid)

    with rasterio.open(output) as result:
        assert result.crs.to_epsg() == 32617 and result.res == (12.5, 12.5)
        assert result.transform == spec.transform and result.shape == spec.shape
        band = result.read(1)
        assert result.nodata == -9999.0
        valid = band != -9999.0
        # El interpolador no contamina el dato con el centinela ni rellena el hueco.
        assert np.allclose(band[valid], 10.0)
        assert not valid[~mask].any()
        hole = reproject_geometry(Point(-79.665 + 50 * 0.0003, 0.975 - 50 * 0.0003), 4326, 32617)
        row, column = result.index(hole.x, hole.y)
        assert band[row - 5 : row + 5, column - 5 : column + 5].max() == -9999.0
    assert 0 < report["coverage_pct"] < 100
    assert report["processing"]["resampling"] == "bilinear"


def test_undeclared_nan_is_treated_as_nodata(tmp_path, grid):
    data = np.full((100, 100), 3.0, dtype="float32")
    data[:50] = np.nan
    source = write_tif(tmp_path / "nan.tif", data, -79.665, 0.975, 0.0003)
    assert {w["code"] for w in inspect_raster(source)["warnings"]} == {"nodata_undeclared", "nan_as_nodata"}
    output, report = _normalize(tmp_path, source, grid)
    with rasterio.open(output) as result:
        band = result.read(1)
        assert np.isfinite(band).all() and set(np.unique(band)) == {-9999.0, 3.0}
    assert 30 < report["coverage_pct"] < 70


def test_area_outside_the_file_stays_nodata(tmp_path, grid):
    spec, mask = grid
    data = np.ones((30, 30), dtype="int16")
    source = write_tif(tmp_path / "parcial.tif", data, -79.66, 0.97, 0.0003, nodata=-1)
    output, report = _normalize(tmp_path, source, grid)
    assert report["coverage_pct"] < 25
    with rasterio.open(output) as result:
        assert (result.read(1)[mask] == -9999.0).mean() > 0.75


def test_fine_continuous_source_uses_average(tmp_path, grid):
    spec, _ = grid
    data = np.fromfunction(lambda r, c: (r + c) % 2, (500, 500), dtype="float32").astype("float32")
    source = write_tif(tmp_path / "fino.tif", data, spec.xmin, spec.ymax, 5.0, crs="EPSG:32617", nodata=-1)
    output, report = _normalize(tmp_path, source, grid)
    assert report["processing"]["resampling"] == "average"
    with rasterio.open(output) as result:
        values = result.read(1)
        assert 0.3 < values[values != -9999.0].mean() < 0.7


def test_categorical_layer_keeps_only_original_classes(tmp_path, grid):
    data = np.zeros((100, 100), dtype="uint8")
    data[:, 50:] = 255
    data[:10, :] = 7
    source = write_tif(tmp_path / "clases.tif", data, -79.665, 0.975, 0.0003, nodata=7)
    output, report = _normalize(tmp_path, source, grid, "categorical")
    with rasterio.open(output) as result:
        assert set(np.unique(result.read(1))) <= {0, 255, 7}
        assert result.nodata == 7 and result.dtypes[0] == "uint8"
    assert report["processing"]["resampling"] == "nearest"


def test_categorical_without_free_value_widens_the_type(tmp_path, grid):
    # Las 256 clases aparecen en cualquier ventana: no queda un valor libre dentro de uint8.
    data = np.fromfunction(lambda r, c: (r * 7 + c) % 256, (256, 256), dtype="int32").astype("uint8")
    source = write_tif(tmp_path / "llena.tif", data, -79.665, 0.975, 0.0001)
    output, _ = _normalize(tmp_path, source, grid, "categorical")
    with rasterio.open(output) as result:
        assert result.dtypes[0] == "int32" and result.nodata == np.iinfo("int32").min


def test_multiband_keeps_every_band(tmp_path, grid):
    data = np.stack([np.full((60, 60), n, dtype="uint16") for n in (100, 200, 300)])
    source = write_tif(tmp_path / "s2.tif", data, -79.66, 0.97, 0.0004, nodata=0)
    output, report = _normalize(tmp_path, source, grid)
    with rasterio.open(output) as result:
        assert result.count == 3
        assert [result.read(b).max() for b in (1, 2, 3)] == [100, 200, 300]
    assert len(report["processing"]["bands"]) == 3


def test_resampling_policy():
    assert choose_resampling("continuous", 5, 12.5)[0] is Resampling.average
    assert choose_resampling("continuous", 12.5, 12.5)[0] is Resampling.bilinear
    assert choose_resampling("continuous", 5000, 12.5)[0] is Resampling.bilinear
    assert choose_resampling("categorical", 10, 12.5)[0] is Resampling.mode
    assert choose_resampling("categorical", 30, 12.5)[0] is Resampling.nearest


@pytest.mark.parametrize(
    "case,code",
    [
        ("sin_crs", "crs_missing"),
        ("lejos", "outside_area"),
        ("vacio", "no_valid_data"),
        ("texto", "unsupported_format"),
    ],
)
def test_invalid_rasters_are_rejected(tmp_path, case, code):
    path = tmp_path / "x.tif"
    data = np.ones((10, 10), dtype="float32")
    if case == "sin_crs":
        write_tif(path, data, -79.66, 0.97, 0.001, crs=None)
    elif case == "lejos":
        write_tif(path, data, -70.0, 5.0, 0.001)
    elif case == "vacio":
        write_tif(path, data * -1, -79.66, 0.97, 0.001, nodata=-1)
    else:
        path.write_text("<VRTDataset/>")
    with pytest.raises(ValidationFailure) as error:
        inspect_raster(path)
    assert error.value.code == code


def test_raster_that_misses_the_grid_fails_normalization(tmp_path, grid):
    source = write_tif(tmp_path / "norte.tif", np.ones((20, 20), dtype="float32"), -79.60, 1.10, 0.001)
    with pytest.raises(ValidationFailure) as error:
        _normalize(tmp_path, source, grid)
    assert error.value.code in ("no_overlap", "no_data_in_perimeter")
