import uuid

import numpy as np
import pytest
import rasterio
from conftest import SAMPLES, job_context, write_geojson
from shapely.geometry import LineString, Polygon

from app.geo.grid import GridSpec, perimeter_mask
from app.geo.variables import NODATA, compute_source, density_raster, distance_raster, statistics
from app.schemas import ImportRequest, VariablesRequest
from app.worker import run_job

# Cuadrícula local de 2 km de lado, con el perímetro en el cuadrado central.
SPEC = GridSpec(32617, 12.5, 649000.0, 106000.0, 651000.0, 108000.0, 160, 160)
PERIMETER = Polygon([(649500, 106500), (650500, 106500), (650500, 107500), (649500, 107500)])
MASK = perimeter_mask(SPEC, PERIMETER)
Y_LINE = 107003.0
LINE = LineString([(648000, Y_LINE), (652000, Y_LINE)])


def centres():
    rows, columns = np.indices(SPEC.shape)
    return SPEC.xmin + (columns + 0.5) * 12.5, SPEC.ymax - (rows + 0.5) * 12.5


def test_distance_is_exact_and_nodata_outside_the_perimeter():
    result = distance_raster(SPEC, MASK, np.array([LINE], dtype=object))
    _, y = centres()
    assert np.allclose(result[MASK], np.abs(y - Y_LINE)[MASK], atol=1e-3)
    assert (result[~MASK] == NODATA).all()


def test_distance_is_zero_inside_water_polygons_and_uses_features_outside():
    water = Polygon([(649600, 106600), (649800, 106600), (649800, 106800), (649600, 106800)])
    far = LineString([(655000, 100000), (655000, 120000)])
    result = distance_raster(SPEC, MASK, np.array([water, far], dtype=object))
    assert (result[MASK] == 0).sum() == pytest.approx(200 * 200 / 156.25, abs=1)
    only_far = distance_raster(SPEC, MASK, np.array([far], dtype=object))
    x, _ = centres()
    assert np.allclose(only_far[MASK], (655000 - x)[MASK], atol=1e-3)


@pytest.mark.parametrize("radius", [100, 500])
def test_density_matches_the_chord_length_divided_by_the_window_area(radius):
    result, area = density_raster(SPEC, MASK, np.array([LINE], dtype=object), radius)
    assert area == pytest.approx(np.pi * radius**2, rel=0.03)
    _, y = centres()
    offset = np.abs(y - Y_LINE)
    chord = 2 * np.sqrt(np.clip(radius**2 - offset**2, 0, None))
    expected = chord / area * 1000
    # La ventana se discretiza en celdas de 12,5 m: el error relativo crece al reducir el radio.
    interior = MASK & (offset < radius * 0.7)
    assert np.allclose(result[interior], expected[interior], rtol=12.5 / radius + 0.03)
    assert np.mean(result[interior] / expected[interior]) == pytest.approx(1, abs=0.04)
    assert (result[MASK & (offset > radius + 25)] == 0).all()
    assert (result[~MASK] == NODATA).all()


def test_density_counts_total_length_once_regardless_of_segments():
    split = [LineString([(648000 + i * 40, Y_LINE), (648040 + i * 40, Y_LINE)]) for i in range(100)]
    whole, _ = density_raster(SPEC, MASK, np.array([LINE], dtype=object), 300)
    pieces, _ = density_raster(SPEC, MASK, np.array(split, dtype=object), 300)
    assert np.allclose(whole, pieces, atol=0.05)


def test_polygon_outlines_do_not_add_density():
    variables, _ = compute_source(
        SPEC, MASK, "waterways", [Polygon([(649600, 106600), (650400, 106600), (650400, 107400)])], 300
    )
    assert variables[1][0] == "dens_drenaje" and variables[1][3][MASK].max() == 0


def test_short_data_extent_is_reported():
    short = LineString([(649900, 107000), (650100, 107000)])
    _, warnings = compute_source(SPEC, MASK, "road_network", [short], 500)
    assert {w["code"] for w in warnings} == {"edge_distance", "edge_density"}
    wide = [LineString([(647000, y), (653000, y)]) for y in (104000, 107000, 110000)]
    assert compute_source(SPEC, MASK, "road_network", wide, 500)[1] == []


def test_statistics_ignore_nodata():
    values = np.full((4, 4), NODATA, dtype="float32")
    values[0] = [1, 2, 3, 4]
    assert statistics(values)["valid_cells"] == 4 and statistics(values)["min"] == 1


def imported_layer(gateway, settings, source, category):
    gateway.features.clear()
    job, _ = job_context(gateway, source, category)
    assert run_job(job, gateway, settings) == "succeeded"
    return gateway.called("complete_ingest")[-1]["r"]


def analysis_context(gateway, settings, tmp_path, corrupt=False):
    perimeter = imported_layer(gateway, settings, SAMPLES / "PRUEBA_sintetica_perimetro.geojson", "perimeter")
    grid = perimeter["grid"] | {"is_test_material": True, "perimeter": gateway.features[0]["geometry"]}
    gateway.reference = grid
    inputs = []
    roads = write_geojson(
        tmp_path / "vias.geojson", [{"type": "LineString", "coordinates": [[-79.69, 0.96], [-79.61, 0.964]]}]
    )
    for role, source in (("road_network", roads), ("waterways", SAMPLES / "PRUEBA_sintetica_cauces.geojson")):
        asset = imported_layer(gateway, settings, source, role)["assets"][0]
        sha = "0" * 64 if corrupt else asset["sha256"]
        inputs.append({"role": role, "version_id": str(uuid.uuid4()), "asset": asset | {"sha256": sha}})
    run_id = str(uuid.uuid4())
    answers = {
        "run": {"id": run_id, "parameters": {"density_radius_m": 300}, "is_test_material": True},
        "grid": grid | {"id": "cuadricula"},
        "inputs": inputs,
    }
    original = gateway.rpc

    def rpc(name, params=None):
        if name == "claim_run":
            gateway.calls.append((name, params))
            return answers
        return original(name, params)

    gateway.rpc = rpc
    return run_id, grid


def test_worker_computes_four_variables_and_registers_their_files(gateway, settings, tmp_path):
    run_id, grid = analysis_context(gateway, settings, tmp_path)
    assert run_job(run_id, gateway, settings) == "succeeded"
    result = gateway.called("complete_run")[0]["r"]
    codes = [v["code"] for v in result["variables"]]
    assert sorted(codes) == ["dens_drenaje", "dens_vial", "dist_cauces", "dist_vias"]
    for variable in result["variables"]:
        with rasterio.open(gateway.root / variable["object_path"]) as dataset:
            assert (dataset.width, dataset.height) == (grid["width"], grid["height"])
            assert dataset.res == (12.5, 12.5) and dataset.nodata == NODATA
            data = dataset.read(1)
            assert int((data != NODATA).sum()) == variable["stats"]["valid_cells"]
            assert dataset.tags()["GEOFLOOD_RUN_ID"] == run_id
        with rasterio.open(gateway.root / variable["preview_path"]) as png:
            alpha = png.read(4)
            assert png.count == 4 and set(np.unique(alpha)) <= {0, 255} and alpha.max() == 255
        west, south, east, north = variable["preview_bounds"]
        assert -79.70 < west < east < -79.60 and 0.92 < south < north < 1.0
    assert result["processing_info"]["grid"]["cells_inside"] == result["variables"][0]["stats"]["valid_cells"]
    assert "test_grid" in {w["code"] for w in result["warnings"]}


def test_worker_rejects_an_input_that_changed(gateway, settings, tmp_path):
    run_id, _ = analysis_context(gateway, settings, tmp_path, corrupt=True)
    assert run_job(run_id, gateway, settings) == "invalid"
    assert gateway.called("fail_run")[0]["p_code"] == "integrity"
    assert not gateway.called("complete_run") and not (gateway.root / "runs").exists()


def test_failure_while_saving_removes_the_files(gateway, settings, tmp_path):
    from app.errors import ApiError

    run_id, _ = analysis_context(gateway, settings, tmp_path)
    gateway.rpc_errors["complete_run"] = ApiError(502, "supabase_error", "caído")
    assert run_job(run_id, gateway, settings) == "failed"
    assert not list((gateway.root / "runs").rglob("*.*"))


def test_request_needs_at_least_one_input_and_a_reasonable_radius():
    with pytest.raises(ValueError):
        VariablesRequest()
    with pytest.raises(ValueError):
        VariablesRequest(waterways_version_id=uuid.uuid4(), density_radius_m=50)
    assert VariablesRequest(road_network_version_id=uuid.uuid4()).density_radius_m == 500


@pytest.mark.parametrize(
    "test_material,license_terms,accepted", [(False, "", False), (False, "ODbL", True), (True, "", True)]
)
def test_license_terms_are_required_for_real_data(test_material, license_terms, accepted):
    body = {
        "category": "perimeter",
        "layer_name": "Capa",
        "source_name": "Fuente",
        "source_date": "2026-01-01",
        "filename": "a.geojson",
        "size_bytes": 10,
        "is_test_material": test_material,
        "license_terms": license_terms,
    }
    if accepted:
        ImportRequest(**body)
    else:
        with pytest.raises(ValueError, match="condiciones de uso"):
            ImportRequest(**body)


def test_variables_endpoint_checks_permission_and_launches(settings, gateway):
    from fastapi.testclient import TestClient
    from test_api import ANALYST, VIEWER, Keys, Runner, auth

    from app.auth import TokenVerifier
    from app.main import create_app

    gateway.access = {ANALYST: {"permissions": ["layers.process"]}, VIEWER: {"permissions": ["layers.read"]}}
    runner = Runner()
    client = TestClient(create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), runner))
    body = {"waterways_version_id": str(uuid.uuid4())}
    assert client.post("/v1/variables", json=body).status_code == 401
    assert client.post("/v1/variables", json=body, headers=auth(VIEWER)).status_code == 403
    assert client.post("/v1/variables", json={}, headers=auth(ANALYST)).status_code == 422
    assert not gateway.called("request_variables") and not runner.jobs
    response = client.post("/v1/variables", json=body, headers=auth(ANALYST))
    assert response.status_code == 202, response.text
    call = gateway.called("request_variables")[0]
    assert call["p_actor"] == ANALYST and call["p"]["density_radius_m"] == 500
    assert len(runner.jobs) == 1
