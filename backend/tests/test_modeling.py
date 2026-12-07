"""Módulo 3: VIF, particiones espaciales sin fuga, entrenamiento, inferencia y trabajo completo."""

import csv
import json
import uuid

import geopandas as gpd
import numpy as np
import pytest
import rasterio
import shapely
from conftest import write_tif
from rasterio.transform import from_origin

from app.geo import modeling
from app.geo.common import ValidationFailure, sha256_file
from app.geo.grid import GridSpec
from app.geo.modeling import (
    Options,
    acceptance,
    assign_folds,
    auc_roc,
    brier,
    outside_buffer,
    positive_cells,
    select_variables,
    train_susceptibility,
    variance_inflation,
    water_from_polygons,
    water_from_raster,
)
from app.geo.variables import write_variable
from app.schemas import ImportRequest, ModelRequest
from app.worker import run_job

# 3 km × 3 km en UTM 17N, con celdas de 12,5 m.
SPEC = GridSpec(32617, 12.5, 650_000, 106_000, 653_000, 109_000, 240, 240)
FAST = Options(block_size_m=500, buffer_m=100, exclusion_m=100, repetitions=2, seed=7)


def scene(signal=True, records=80, seed=3):
    """Terreno sintético: las zonas bajas son las que registran inundaciones."""
    rng = np.random.default_rng(seed)
    rows, columns = np.mgrid[0 : SPEC.height, 0 : SPEC.width]
    low = np.sin(columns / 17.0) + np.cos(rows / 23.0)
    stack = {
        "elevacion": 20 + 8 * low + rng.normal(0, 0.5, low.shape),
        "copia": 40 + 16 * low + rng.normal(0, 0.2, low.shape),
        "ruido": rng.normal(0, 1, low.shape),
    }
    pool = np.flatnonzero((low < -0.9).ravel()) if signal else np.arange(low.size)
    cells = rng.choice(pool, size=records, replace=False)
    r, c = np.unravel_index(cells, SPEC.shape)
    points = shapely.points(SPEC.xmin + (c + 0.5) * 12.5, SPEC.ymax - (r + 0.5) * 12.5)
    water = np.zeros(SPEC.shape, dtype=bool)
    water[:, :12] = True
    return stack, ~water, water, list(points)


def test_vif_removes_redundant_and_constant_variables():
    rng = np.random.default_rng(0)
    a, c = rng.normal(size=500), rng.normal(size=500)
    matrix = np.column_stack([a, a + rng.normal(0, 0.05, 500), c, np.full(500, 3.0)])
    kept, report = select_variables(matrix, ["a", "casi_a", "c", "constante"], threshold=5)
    assert len(kept) == 2 and "c" in kept
    removed = [code for code in ("a", "casi_a") if code not in kept][0]
    assert report[removed]["reason"] == "collinear" and report[removed]["vif"] > 5
    assert report["constante"] == {"included": False, "vif": None, "reason": "constant"}
    assert all(report[code]["vif"] < 5 for code in kept)
    exact = variance_inflation(np.column_stack([a, c, a + c]))
    assert np.isinf(exact).all()
    assert variance_inflation(a[:, None]).tolist() == [1.0]
    with pytest.raises(ValueError):
        variance_inflation(matrix)
    with pytest.raises(ValidationFailure):
        select_variables(np.ones((10, 2)), ["x", "y"], 5)


def test_metrics_match_hand_computed_values():
    labels = np.array([0, 0, 1, 1])
    assert auc_roc(labels, np.array([0.1, 0.4, 0.35, 0.8])) == pytest.approx(0.75)
    assert auc_roc(labels, np.array([0.5, 0.5, 0.5, 0.5])) == pytest.approx(0.5)
    assert auc_roc(labels, np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    assert brier(labels, np.array([0.0, 0.0, 1.0, 0.5])) == pytest.approx(0.0625)
    with pytest.raises(ValueError):
        auc_roc(np.ones(3), np.ones(3))


def test_population_brier_is_zero_skill_without_information_and_one_with_it():
    labels = np.array([1] * 20 + [0] * 20)
    # Sin información: el modelo repite la prevalencia de la muestra (0,5).
    blind = modeling.population_brier(labels, np.full(40, 0.5), candidates=20_000)
    assert blind["prevalence"] == pytest.approx(20 / 20_020)
    assert blind["skill"] == pytest.approx(0.0, abs=1e-6) and blind["brier"] == pytest.approx(
        blind["reference"], rel=1e-6
    )
    # La prevalencia real es baja: el Brier cae por debajo de 0,10 aunque el modelo no sepa nada. Eso es lo que
    # la habilidad deja ver.
    assert blind["brier"] < 0.01
    perfect = modeling.population_brier(labels, np.where(labels == 1, 0.999999, 0.000001), candidates=20_000)
    assert perfect["skill"] > 0.99 and perfect["brier"] < perfect["reference"]
    # Con la misma proporción en la muestra y en la población, la corrección no cambia nada.
    even = modeling.population_brier(labels, np.where(labels == 1, 0.8, 0.2), candidates=20)
    assert even["brier"] == pytest.approx(brier(labels, np.where(labels == 1, 0.8, 0.2)))


def test_profiles_are_recorded_and_the_regularized_one_is_smaller():
    standard, regularized = modeling.PROFILES["standard"], modeling.PROFILES["regularized"]
    assert standard is modeling.PARAMS and Options().profile == "standard"
    assert regularized["num_leaves"] < standard["num_leaves"] and regularized["lambda_l2"] > standard["lambda_l2"]
    assert regularized["deterministic"] and regularized["num_threads"] == 1
    stack, valid, water, records = scene()
    summary = train_susceptibility(SPEC, stack, valid, water, records, FAST)["summary"]
    assert summary["profile"] == "standard" and summary["hyperparameters"]["num_leaves"] == standard["num_leaves"]
    population = summary["population_brier"]
    assert 0 < population["prevalence"] < 0.5 and 0 < population["brier"]["mean"] < 0.05
    # La habilidad puede ser negativa: con tanta celda no inundada, unas pocas falsas alarmas pesan más que el
    # acierto sobre las inundadas. Es lo que esta métrica debe mostrar, no ocultar.
    assert population["skill"]["mean"] <= 1
    regular = train_susceptibility(
        SPEC, stack, valid, water, records, Options(**{**FAST.__dict__, "profile": "regularized"})
    )
    assert regular["summary"]["profile"] == "regularized" and regular["summary"]["auc"]["mean"] > 0.8


def test_blocks_are_balanced_and_buffer_keeps_distance():
    positives = np.array([9, 7, 5, 3, 2, 1, 0, 0])
    folds = assign_folds(positives, np.full(8, 100), seed=1)
    assert sorted(set(folds)) == [0, 1, 2, 3, 4]
    assert all(positives[folds == f].sum() > 0 for f in range(5))
    with pytest.raises(ValidationFailure) as failure:
        assign_folds(np.array([4, 4, 0, 0, 0, 0]), np.full(6, 10), seed=1)
    assert failure.value.code == "insufficient_blocks"
    x = np.array([500.0, 1000.0, 1099.0, 1101.0, 1500.0])
    y = np.full(5, 500.0)
    block = np.array([[0, 0]])  # cubre de 0 a 1000 m
    assert outside_buffer(x, y, block, 1000, 100).tolist() == [False, False, False, True, True]
    assert outside_buffer(x, y, block, 1000, 0).tolist() == [False, False, True, True, True]


def test_no_training_cell_comes_near_the_evaluated_blocks(monkeypatch):
    stack, valid, water, records = scene()
    rows, columns = np.indices(SPEC.shape)
    # Variable auxiliar que identifica cada celda para reconstruir qué se usó en cada ajuste.
    stack = {"celda": (rows * SPEC.width + columns).astype("float64"), "elevacion": stack["elevacion"]}
    seen: list = []
    train, predict = modeling._train, modeling._predict

    def spy_train(matrix, labels, names, seed, profile="standard"):
        seen.append(("train", matrix[:, names.index("celda")].astype(int)))
        return train(matrix, labels, names, seed, profile)

    def spy_predict(booster, matrix):
        seen.append(("test", matrix[:, booster.feature_name().index("celda")].astype(int)))
        return predict(booster, matrix)

    monkeypatch.setattr(modeling, "_train", spy_train)
    monkeypatch.setattr(modeling, "_predict", spy_predict)
    options = Options(block_size_m=500, buffer_m=150, exclusion_m=100, repetitions=2, seed=7, vif_threshold=50)
    train_susceptibility(SPEC, stack, valid, water, records, options)

    def centres(cells):
        r, c = np.divmod(cells, SPEC.width)
        return SPEC.xmin + (c + 0.5) * 12.5, SPEC.ymax - (r + 0.5) * 12.5

    pairs = [(seen[i][1], seen[i + 1][1]) for i in range(0, 2 * 5 * options.repetitions, 2)]
    for used, evaluated in pairs:
        ux, uy = centres(used)
        ex, ey = centres(evaluated)
        test_blocks = np.unique(np.column_stack([ex // 500, ey // 500]).astype(int), axis=0)
        train_blocks = {tuple(b) for b in np.column_stack([ux // 500, uy // 500]).astype(int)}
        assert not train_blocks & {tuple(b) for b in test_blocks}
        assert outside_buffer(ux, uy, test_blocks, 500, 150).all()


def test_real_signal_is_learned_and_probabilities_cover_only_valid_cells():
    stack, valid, water, records = scene()
    result = train_susceptibility(SPEC, stack, valid, water, records, FAST)
    summary = result["summary"]
    assert summary["auc"]["mean"] > 0.85 and summary["brier"]["mean"] < summary["brier_baseline"] == 0.25
    probability = result["probability"]
    assert (probability[~valid] == -9999).all()
    assert probability[valid].min() >= 0 and probability[valid].max() <= 1
    assert len(result["models"]) == FAST.repetitions
    assert len(result["variables"]) == 2 and {"elevacion", "copia"} - set(result["variables"])
    folds = [m for m in result["metrics"] if m["scope"] == "fold"]
    assert len(folds) == 5 * FAST.repetitions
    assert all(m["test_positives"] == m["test_negatives"] for m in folds)
    assert sum(f["positives"] for f in summary["folds"]) == summary["positive_cells"]

    header = result["dataset_header"]
    rows = [dict(zip(header, row, strict=True)) for row in result["dataset_rows"]]
    assert len(rows) == summary["positive_cells"] * (1 + FAST.repetitions)
    points = shapely.MultiPoint(records)
    for row in rows:
        assert valid[row["fila"], row["columna"]]
        distance = points.distance(shapely.Point(row["x"], row["y"]))
        assert distance < 9 if row["inundada"] else distance > FAST.exclusion_m
    # Una celda de un bloque nunca cambia de partición.
    assert len({(r["bloque"], r["particion"]) for r in rows}) == len({r["bloque"] for r in rows})

    again = train_susceptibility(SPEC, stack, valid, water, records, FAST)
    assert np.array_equal(again["probability"], probability) and again["metrics"] == result["metrics"]
    assert again["models"] == result["models"]


def test_without_signal_the_model_is_not_accepted():
    stack, valid, water, records = scene(signal=False)
    result = train_susceptibility(SPEC, stack, valid, water, records, FAST)
    assert 0.3 < result["summary"]["auc"]["mean"] < 0.7
    target, notes = acceptance(result["summary"])
    assert not target["met"] and notes[0]["code"] == "target_not_met"
    assert acceptance({"auc": {"mean": 0.95}, "brier": {"mean": 0.08}}) == (
        {"min_auc": 0.92, "max_brier": 0.1, "met": True},
        [],
    )


@pytest.mark.parametrize(
    "records,options,code",
    [(10, FAST, "insufficient_records"), (80, Options(exclusion_m=5000, block_size_m=500), "insufficient_negatives")],
)
def test_insufficient_data_is_explained(records, options, code):
    stack, valid, water, points = scene(records=records)
    with pytest.raises(ValidationFailure) as failure:
        train_susceptibility(SPEC, stack, valid, water, points, options)
    assert failure.value.code == code


def test_records_are_counted_once_per_cell_and_water_is_reported():
    valid = np.ones(SPEC.shape, dtype=bool)
    water = np.zeros(SPEC.shape, dtype=bool)
    water[0, :] = True
    valid &= ~water
    inside = shapely.Point(650_030, 108_930)
    records = [
        inside,
        shapely.Point(650_031, 108_931),
        shapely.Point(650_030, 108_995),  # sobre agua
        shapely.Point(700_000, 108_930),  # fuera
        shapely.box(650_100, 108_800, 650_150, 108_850),  # 4 × 4 celdas
        shapely.box(650_201, 108_801, 650_202, 108_802),  # menor que una celda
        None,
    ]
    marked, counts = positive_cells(SPEC, valid, water, records)
    assert counts == {"records": 6, "used": 4, "on_water": 1, "outside_valid_area": 1}
    assert marked.sum() == 1 + 16 + 1


def test_water_comes_from_polygons_and_classified_rasters(tmp_path):
    lake = shapely.box(650_000, 106_000, 650_125, 106_125)
    line = shapely.LineString([(650_000, 107_000), (653_000, 107_000)])
    assert water_from_polygons(SPEC, [lake, line, None]).sum() == 100
    assert not water_from_polygons(SPEC, [line]).any()

    scl = np.full((150, 150), 4, dtype="uint8")
    scl[:, :10] = 6
    path = write_tif(tmp_path / "scl.tif", scl, 650_000, 109_000, 20, crs="EPSG:32617", nodata=0)
    found, rule, uncovered = water_from_raster(path, SPEC)
    assert rule["water_value"] == 6 and uncovered == 0 and found[:, :15].all() and not found[:, 17:].any()
    binary = np.zeros((100, 100), dtype="uint8")
    binary[:5] = 1
    path = write_tif(tmp_path / "binaria.tif", binary, 650_000, 109_000, 20, crs="EPSG:32617")
    found, rule, uncovered = water_from_raster(path, SPEC)
    assert rule["water_value"] == 1 and found[0, 0] and uncovered > 0.5
    for name, data in (("alta", np.full((10, 10), 40, "uint8")), ("real", np.full((10, 10), 0.5, "float32"))):
        bad = write_tif(tmp_path / f"{name}.tif", data, 650_000, 109_000, 20, crs="EPSG:32617")
        with pytest.raises(ValidationFailure) as failure:
            water_from_raster(bad, SPEC)
        assert failure.value.code == "water_mask_values"
    broken = tmp_path / "roto.tif"
    broken.write_bytes(b"II*\x00roto")
    with pytest.raises(ValidationFailure):
        water_from_raster(broken, SPEC)


def model_context(gateway, tmp_path, corrupt=False, with_water=True):
    stack, _, _, records = scene()

    def asset(local, name):
        gateway.put(name, local)
        return {"bucket": "geodata", "object_path": name, "sha256": "0" * 64 if corrupt else sha256_file(local)}

    variables = []
    for code, values in stack.items():
        path = tmp_path / f"{code}.tif"
        write_variable(SPEC, values.astype("float32"), path, {})
        variables.append({"code": code, "name": code.title(), "unit": "m"} | asset(path, f"runs/r/{code}.tif"))

    def package(name, geometries):
        path = tmp_path / f"{name}.gpkg"
        frame = gpd.GeoDataFrame(geometry=geometries, crs=32617).to_crs(4326)
        frame.to_file(path, driver="GPKG", engine="pyogrio")
        return asset(path, f"processed/{name}.gpkg")

    inputs = [{"role": "flood_inventory", "version_id": str(uuid.uuid4()), "asset": package("inventario", records)}]
    if with_water:
        river = shapely.box(650_000, 106_000, 650_150, 109_000)
        inputs.append({"role": "waterways", "version_id": str(uuid.uuid4()), "asset": package("cauces", [river])})
        mask = np.full((100, 100), 4, dtype="uint8")
        mask[:5] = 6
        path = write_tif(tmp_path / "scl.tif", mask, 650_000, 109_000, 20, crs="EPSG:32617", nodata=0)
        inputs.append({"role": "water_mask", "version_id": str(uuid.uuid4()), "asset": asset(path, "uploads/scl.tif")})

    wgs = gpd.GeoSeries([shapely.box(*SPEC.bounds).buffer(-1)], crs=32617).to_crs(4326)
    model_id = str(uuid.uuid4())
    context = {
        "model": {
            "id": model_id,
            "is_test_material": True,
            "parameters": {"block_size_m": 500, "buffer_m": 100, "exclusion_m": 100, "repetitions": 2, "seed": 7},
        },
        "grid": SPEC.as_record() | {"id": "cuadricula", "perimeter": json.loads(shapely.to_geojson(wgs.iloc[0]))},
        "variables": variables,
        "inputs": inputs,
    }
    original = gateway.rpc

    def rpc(name, params=None):
        if name == "claim_model":
            gateway.calls.append((name, params))
            return context
        return original(name, params)

    gateway.rpc = rpc
    return model_id


def test_worker_trains_and_registers_model_dataset_and_map(gateway, settings, tmp_path):
    model_id = model_context(gateway, tmp_path)
    assert run_job(model_id, gateway, settings) == "succeeded"
    result = gateway.called("complete_model")[0]["r"]
    assert {a["kind"] for a in result["assets"]} == {"model", "dataset", "contributions", "class_polygons"}
    for item in [*result["assets"], *result["maps"]]:
        stored = gateway.root / item["object_path"]
        assert stored.stat().st_size == item["size_bytes"] and sha256_file(stored) == item["sha256"]
    mapped = result["maps"][0]
    with rasterio.open(gateway.root / mapped["object_path"]) as dataset:
        data = dataset.read(1)
        assert dataset.transform.almost_equals(from_origin(650_000, 109_000, 12.5, 12.5))
        assert dataset.tags()["GEOFLOOD_MODEL_ID"] == model_id
        assert (data[:, :12] == -9999).all() and (data[:8, :160] == -9999).all()  # río y clase agua
        valid = data[data != -9999]
        assert valid.min() >= 0 and valid.max() <= 1 and valid.size == result["summary"]["valid_cells"]
    assert mapped["scale"]["low"] == 0 and mapped["scale"]["high"] == 1
    assert (gateway.root / mapped["preview_path"]).exists()
    bundle = json.loads((gateway.root / f"models/{model_id}/modelo_lightgbm.json").read_text(encoding="utf-8"))
    assert len(bundle["models"]) == 2 and bundle["variables"] == result["summary"]["variables"]
    with (gateway.root / f"models/{model_id}/conjunto_entrenamiento.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3 * result["summary"]["positive_cells"]
    assert {v["code"] for v in result["variables"]} == {"elevacion", "copia", "ruido"}
    codes = {w["code"] for w in result["warnings"]}
    assert {"test_material", "relative_probability", "water_mask_coverage"} <= codes
    assert "water_not_excluded" not in codes
    assert set(result["summary"]["water_sources"]) == {"waterways", "water_mask"}
    assert result["processing_info"]["software"]["lightgbm"]
    assert result["summary"]["profile"] == "regularized"  # perfil de los modelos nuevos
    assert result["summary"]["hyperparameters"]["num_leaves"] == 4


def test_worker_warns_when_water_is_not_excluded(gateway, settings, tmp_path):
    model_id = model_context(gateway, tmp_path, with_water=False)
    assert run_job(model_id, gateway, settings) == "succeeded"
    codes = {w["code"] for w in gateway.called("complete_model")[0]["r"]["warnings"]}
    assert "water_not_excluded" in codes


def test_worker_rejects_altered_inputs_and_cleans_up(gateway, settings, tmp_path):
    model_id = model_context(gateway, tmp_path, corrupt=True)
    assert run_job(model_id, gateway, settings) == "invalid"
    assert gateway.called("fail_model")[0]["p_code"] == "integrity"
    assert not (gateway.root / "models").exists()


def test_worker_removes_files_if_saving_fails(gateway, settings, tmp_path):
    from app.errors import ApiError

    model_id = model_context(gateway, tmp_path)
    gateway.rpc_errors["complete_model"] = ApiError(502, "supabase_error", "caído")
    assert run_job(model_id, gateway, settings) == "failed"
    assert gateway.called("fail_model")[0]["p_code"] == "processing_error"
    assert not list((gateway.root / "models").rglob("*.*"))


def test_request_defaults_were_fixed_in_advance():
    body = ModelRequest(variables_run_id=uuid.uuid4(), flood_inventory_version_id=uuid.uuid4())
    assert body.model_dump(exclude={"variables_run_id", "flood_inventory_version_id"}, exclude_none=True) == {
        "vif_threshold": 5,
        "block_size_m": 1000,
        "buffer_m": 250,
        "exclusion_m": 200,
        "negative_ratio": 1,
        "repetitions": 10,
        "seed": 42,
    }
    assert Options() == Options(**body.model_dump(include=set(Options.__dataclass_fields__)))
    with pytest.raises(ValueError):
        ModelRequest(variables_run_id=uuid.uuid4(), flood_inventory_version_id=uuid.uuid4(), block_size_m=100)
    mask = ImportRequest(
        category="water_mask",
        layer_name="Agua",
        source_name="Sentinel-2",
        source_date="2026-01-01",
        filename="scl.tif",
        size_bytes=10,
        license_terms="Copernicus",
    )
    assert mask.data_type == "raster" and mask.value_type == "categorical"


def test_models_endpoint_checks_permission_launches_and_reports_trigger_failure(settings, gateway):
    from fastapi.testclient import TestClient
    from test_api import ANALYST, VIEWER, Keys, Runner, auth

    from app.auth import TokenVerifier
    from app.main import create_app

    gateway.access = {ANALYST: {"permissions": ["layers.process"]}, VIEWER: {"permissions": ["layers.read"]}}
    runner = Runner()
    client = TestClient(create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), runner))
    body = {"variables_run_id": str(uuid.uuid4()), "flood_inventory_version_id": str(uuid.uuid4())}
    assert client.post("/v1/models", json=body).status_code == 401
    assert client.post("/v1/models", json=body, headers=auth(VIEWER)).status_code == 403
    assert client.post("/v1/models", json={}, headers=auth(ANALYST)).status_code == 422
    assert not gateway.called("request_model") and not runner.jobs
    response = client.post("/v1/models", json=body, headers=auth(ANALYST))
    assert response.status_code == 202, response.text
    call = gateway.called("request_model")[0]
    assert call["p_actor"] == ANALYST and call["p"]["buffer_m"] == 250
    assert len(runner.jobs) == 1

    def broken(_):
        raise RuntimeError("sin cola")

    runner.start = broken
    assert client.post("/v1/models", json=body, headers=auth(ANALYST)).status_code == 502
    assert gateway.called("fail_model")[0]["p_code"] == "trigger_failed"
