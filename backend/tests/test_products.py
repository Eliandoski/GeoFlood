"""Módulo 4: clases Jenks, contribuciones SHAP, archivos del modelo y consulta por punto."""

import itertools
import json
import uuid

import lightgbm as lgb
import numpy as np
import pytest
import rasterio
from rasterio.warp import transform
from test_modeling import SPEC, model_context

from app.errors import ApiError
from app.explanations import ModelFiles
from app.geo import explain
from app.geo.classify import CLASSES, class_table, classify, jenks_breaks
from app.geo.common import ValidationFailure, sha256_file
from app.geo.export import classes_geojson
from app.geo.explain import contributions, summarize
from app.worker import run_job


def spread(values):
    return float(((values - values.mean()) ** 2).sum()) if values.size else 0.0


def best_by_brute_force(values, classes):
    data = np.sort(values)
    options = itertools.combinations(range(1, data.size), classes - 1)
    return min(sum(spread(part) for part in np.split(data, cuts)) for cuts in options)


@pytest.mark.parametrize("seed", range(4))
def test_jenks_finds_the_optimal_partition(seed):
    values = np.random.default_rng(seed).gamma(2, 1, 18)
    breaks, fit = jenks_breaks(values)
    data = np.sort(values)
    parts = [
        data[(data > low) & (data <= high)] if number else data[data <= high]
        for number, (low, high) in enumerate(zip(breaks[:-1], breaks[1:], strict=True))
    ]
    assert sum(part.size for part in parts) == data.size and all(part.size for part in parts)
    total = sum(spread(part) for part in parts)
    assert total == pytest.approx(best_by_brute_force(values, 5), rel=1e-9)
    assert fit == pytest.approx(1 - total / spread(values), rel=1e-9)
    assert breaks[0] == data[0] and breaks[-1] == data[-1]


def test_jenks_separates_clear_groups_in_a_large_sample():
    rng = np.random.default_rng(2)
    centres = [0.05, 0.25, 0.5, 0.7, 0.95]
    values = np.concatenate([rng.normal(c, 0.01, 4000 + 500 * i) for i, c in enumerate(centres)])
    breaks, fit = jenks_breaks(values)
    assert fit > 0.99 and len(breaks) == 6
    for low, cut, high in zip(centres[:-1], breaks[1:-1], centres[1:], strict=True):
        assert low + 0.03 < cut < high - 0.03


@pytest.mark.parametrize("values", [np.ones(50), np.array([1.0, 2, 3, 4] * 10)])
def test_jenks_needs_five_distinct_values(values):
    with pytest.raises(ValidationFailure) as failure:
        jenks_breaks(values)
    assert failure.value.code == "insufficient_values"


def test_jenks_rejects_values_squeezed_into_few_intervals():
    values = np.concatenate([np.linspace(0, 1e-6, 3000), [1.0]])
    with pytest.raises(ValidationFailure):
        jenks_breaks(values)


def test_each_cell_gets_the_class_of_its_interval():
    probability = np.array([[0.0, 0.2, 0.2000001, 0.4], [0.6, 0.8, 1.0, -9999]], dtype="float32")
    valid = probability != -9999
    breaks = [0.0, float(np.float32(0.2)), float(np.float32(0.4)), 0.6000000238, 0.8000000119, 1.0]
    classes = classify(probability, valid, breaks)
    assert classes.tolist() == [[1, 1, 2, 2], [3, 4, 5, 0]]
    table = class_table(classes, breaks, 156.25)
    assert [row["cells"] for row in table] == [2, 2, 1, 1, 1] and [row["name"] for row in table] == list(CLASSES)
    assert sum(row["pct"] for row in table) == pytest.approx(100, abs=0.05)
    assert table[0]["area_km2"] == pytest.approx(2 * 156.25 / 1e6, abs=1e-4)


def trained(seed=0, constant_trees=False):
    rng = np.random.default_rng(seed)
    features = rng.normal(size=(600, 4))
    labels = (features[:, 0] + 0.5 * features[:, 1] * features[:, 2] + rng.normal(0, 0.3, 600) > 0).astype(int)
    parameters = {"objective": "binary", "num_leaves": 7, "max_depth": 3, "verbosity": -1, "seed": seed}
    if constant_trees:
        parameters["min_data_in_leaf"] = 1000  # ninguna división posible
    booster = lgb.train(parameters, lgb.Dataset(features, label=labels), num_boost_round=30)
    return booster, features


def test_shap_matches_lightgbm_exactly_and_adds_up_to_the_score():
    (first, features), (second, _) = trained(0), trained(1)
    models = [first.model_to_string(), second.model_to_string()]
    result = contributions(models, features)
    direct = sum(m.predict(features, pred_contrib=True) for m in (first, second)) / 2
    assert np.abs(result["values"] - direct[:, :-1]).max() < 1e-9
    assert result["base"] == pytest.approx(direct[0, -1], abs=1e-9)
    score = sum(m.predict(features, raw_score=True) for m in (first, second)) / 2
    assert np.abs(result["values"].sum(axis=1) + result["base"] - score).max() < 1e-9
    assert result["checks"]["cells"] == 500 and result["checks"]["max_additivity_error"] < 1e-9


def test_shap_of_a_model_without_splits_is_zero():
    booster, features = trained(constant_trees=True)
    result = contributions([booster.model_to_string()], features)
    assert not result["values"].any()


def test_shap_rejects_missing_values_and_inconsistencies(monkeypatch):
    booster, features = trained()
    holes = features.copy()
    holes[0, 0] = np.nan
    with pytest.raises(ValueError):
        contributions([booster.model_to_string()], holes)
    monkeypatch.setattr(explain, "_add_tree", lambda total, *_: None)
    with pytest.raises(ValidationFailure) as failure:
        contributions([booster.model_to_string()], features)
    assert failure.value.code == "inconsistent_explanation"
    monkeypatch.undo()
    with pytest.raises(ValueError):
        explain._splits({"split_feature": 0, "threshold": "1||2", "decision_type": "=="})
    with pytest.raises(ValueError):
        explain._add_tree(np.zeros((2, 3)), booster, np.zeros((1, 3)), 0, [(0, 0.0)] * 17)


def test_summary_ranks_variables_and_describes_their_effect():
    features = np.column_stack([np.linspace(0, 1, 1000), np.repeat([0.0, 5.0], [900, 100])])
    values = np.column_stack([features[:, 0] - 0.5, np.where(features[:, 1] > 0, 0.01, -0.001)])
    first, second = summarize(["x", "casi_cero"], features, values)
    assert first["code"] == "x" and first["share"] + second["share"] == pytest.approx(1, abs=1e-3)
    assert len(first["dependence"]) == 10 and sum(g["cells"] for g in first["dependence"]) == 1000
    effects = [g["contribution"] for g in first["dependence"]]
    assert effects == sorted(effects) and effects[0] < 0 < effects[-1]
    assert 1 <= len(second["dependence"]) <= 2 and sum(g["cells"] for g in second["dependence"]) == 1000
    flat = summarize(["c"], np.ones((10, 1)), np.zeros((10, 1)))[0]
    assert flat["share"] == 0 and flat["dependence"][0]["cells"] == 10


@pytest.fixture
def finished(gateway, settings, tmp_path):
    model_id = model_context(gateway, tmp_path)
    assert run_job(model_id, gateway, settings) == "succeeded"
    return model_id, gateway.called("complete_model")[0]["r"]


def test_training_also_delivers_classes_and_explanation(gateway, finished):
    model_id, result = finished
    maps = {m["kind"]: m for m in result["maps"]}
    assert set(maps) == {"probability", "classes"}
    classified = maps["classes"]
    assert len(classified["breaks"]) == 6 and classified["stats"]["min"] == 1 and classified["stats"]["max"] == 5
    with rasterio.open(gateway.root / maps["probability"]["object_path"]) as dataset:
        probability = dataset.read(1)
    with rasterio.open(gateway.root / classified["object_path"]) as dataset:
        classes = dataset.read(1)
        assert dataset.nodata == 0 and dataset.tags()["GEOFLOOD_MODEL_ID"] == model_id
    valid = probability != -9999
    assert ((classes > 0) == valid).all() and set(np.unique(classes[valid])) == {1, 2, 3, 4, 5}
    assert (classes == classify(probability, valid, classified["breaks"])).all()
    assert sum(row["cells"] for row in classified["classes"]) == valid.sum()
    with rasterio.open(gateway.root / classified["preview_path"]) as png:
        assert set(np.unique(png.read(4))) <= {0, 255}

    assert {a["kind"] for a in result["assets"]} == {"model", "dataset", "contributions", "class_polygons"}
    polygons = next(a for a in result["assets"] if a["kind"] == "class_polygons")
    assert sha256_file(gateway.root / polygons["object_path"]) == polygons["sha256"]
    stored_polygons = json.loads((gateway.root / polygons["object_path"]).read_text(encoding="utf-8"))
    recomputed = classes_geojson(gateway.root / classified["object_path"], classified["breaks"], {})
    assert stored_polygons == json.loads(json.dumps(recomputed))
    assert "polygons_not_stored" not in {w["code"] for w in result["warnings"]}
    codes = result["summary"]["variables"]
    assert sorted(item["code"] for item in result["shap"]) == sorted(codes)
    assert result["summary"]["explanation"]["checks"]["max_additivity_error"] < 1e-6
    assert result["summary"]["classification"]["breaks"] == classified["breaks"]
    assert "relative_classes" in {w["code"] for w in result["warnings"]}
    stored = next(a for a in result["assets"] if a["kind"] == "contributions")
    assert sha256_file(gateway.root / stored["object_path"]) == stored["sha256"]
    json.dumps(result)  # todo debe poder viajar a la base


def explainer(gateway, result, tmp_path):
    def select(table, params):
        if table == "model_assets":
            return [a for a in result["assets"] if a["kind"] == "contributions"]
        return result["variables"]

    gateway.select = select
    return ModelFiles(gateway, tmp_path / "cache")


def centre(row, column):
    x, y = SPEC.xmin + (column + 0.5) * 12.5, SPEC.ymax - (row + 0.5) * 12.5
    longitude, latitude = transform(f"EPSG:{SPEC.epsg}", "EPSG:4326", [x], [y])
    return longitude[0], latitude[0]


def test_a_point_is_explained_consistently_with_the_model(gateway, finished, tmp_path):
    model_id, result = finished
    store = explainer(gateway, result, tmp_path)
    downloads = []
    original = gateway.download
    gateway.download = lambda *args: (downloads.append(args[1]), original(*args))[1]
    maps = {m["kind"]: m for m in result["maps"]}
    with rasterio.open(gateway.root / maps["probability"]["object_path"]) as dataset:
        probability = dataset.read(1)
    bundle = json.loads((gateway.root / f"models/{model_id}/modelo_lightgbm.json").read_text(encoding="utf-8"))
    for row, column in ((100, 50), (200, 200)):
        answer = store.explain(model_id, *centre(row, column))
        assert answer["probability"] == pytest.approx(float(probability[row, column]), abs=1e-4)
        assert answer["class_name"] == CLASSES[answer["class"] - 1]
        assert [abs(c["contribution"]) for c in answer["contributions"]] == sorted(
            [abs(c["contribution"]) for c in answer["contributions"]], reverse=True
        )
        values = {c["code"]: c["value"] for c in answer["contributions"]}
        assert set(values) == set(bundle["variables"]) and all(c["name"] for c in answer["contributions"])
        features = np.array([[values[code] for code in bundle["variables"]]])
        boosters = [lgb.Booster(model_str=text) for text in bundle["models"]]
        score = np.mean([b.predict(features, raw_score=True)[0] for b in boosters])
        assert answer["score"] == pytest.approx(score, abs=1e-3)
    assert len(downloads) == 1  # el archivo se descarga una sola vez


@pytest.mark.parametrize("where", ["water", "far"])
def test_points_without_result_are_explained_as_such(gateway, finished, tmp_path, where):
    model_id, result = finished
    point = centre(100, 3) if where == "water" else (-78.0, 0.2)
    with pytest.raises(ApiError) as error:
        explainer(gateway, result, tmp_path).explain(model_id, *point)
    assert error.value.status == 404 and error.value.code == "outside_area"


def test_altered_or_missing_explanations_are_refused(gateway, finished, tmp_path):
    model_id, result = finished
    store = explainer(gateway, result, tmp_path)
    asset = next(a for a in result["assets"] if a["kind"] == "contributions")
    asset["sha256"] = "0" * 64
    with pytest.raises(ApiError) as error:
        store.explain(model_id, *centre(100, 50))
    assert error.value.code == "integrity" and not list((tmp_path / "cache").iterdir())
    gateway.select = lambda table, params: []
    with pytest.raises(ApiError) as error:
        store.explain(model_id, *centre(100, 50))
    assert error.value.status == 404 and "Entrena uno nuevo" in error.value.message


def test_only_a_few_explanation_files_are_kept(gateway, finished, tmp_path):
    _, result = finished
    store = explainer(gateway, result, tmp_path)
    for _ in range(5):
        store.explain(str(uuid.uuid4()), *centre(100, 50))
        store._verified.clear()
    assert len(list((tmp_path / "cache").glob("*.tif"))) == 3


def test_explain_endpoint_requires_a_reader(settings, gateway):
    from fastapi.testclient import TestClient
    from test_api import ANALYST, VIEWER, Keys, Runner, auth

    from app.auth import TokenVerifier
    from app.main import create_app

    gateway.access = {ANALYST: {"permissions": []}, VIEWER: {"permissions": ["layers.read"]}}
    app = create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), Runner())
    asked = []
    app.state.model_files.explain = lambda *args: asked.append(args) or {"class": 1}
    client = TestClient(app)
    url = f"/v1/models/{uuid.uuid4()}/explain"
    point = {"longitude": -79.65, "latitude": 0.96}
    assert client.post(url, json=point).status_code == 401
    assert client.post(url, json=point, headers=auth(ANALYST)).status_code == 403
    assert client.post(url, json={"longitude": 500, "latitude": 0}, headers=auth(VIEWER)).status_code == 422
    assert client.post("/v1/models/abc/explain", json=point, headers=auth(VIEWER)).status_code == 422
    assert not asked
    assert client.post(url, json=point, headers=auth(VIEWER)).json() == {"class": 1}
    assert asked[0][1:] == (-79.65, 0.96)
