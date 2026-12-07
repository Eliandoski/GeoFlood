"""Módulo 5: exportación de clases en GeoJSON y publicación de modelos desde la API."""

import json
import uuid

import numpy as np
import pytest
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from test_modeling import SPEC
from test_products import explainer, finished  # noqa: F401  (fixture)

from app.errors import ApiError
from app.geo.classify import write_classes
from app.geo.export import classes_geojson

BREAKS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def test_polygons_keep_class_area_and_holes(tmp_path):
    classes = np.zeros(SPEC.shape, dtype="uint8")
    classes[10:30, 10:30] = 2
    classes[15:20, 15:20] = 5  # un hueco de otra clase dentro
    classes[100:110, 200:210] = 1
    path = tmp_path / "clases.tif"
    write_classes(SPEC, classes, path, {})
    result = classes_geojson(path, BREAKS, {"modelo_numero": 3})
    assert result["metadata"] == {"modelo_numero": 3, "celda_m2": 156.25}
    by_class = {}
    for feature in result["features"]:
        properties = feature["properties"]
        by_class.setdefault(properties["clase"], []).append(properties["area_m2"])
        assert properties["probabilidad_desde"] == BREAKS[properties["clase"] - 1]
        assert properties["probabilidad_hasta"] == BREAKS[properties["clase"]]
    assert {k: sum(v) for k, v in by_class.items()} == {
        2: (400 - 25) * 156.25,
        5: 25 * 156.25,
        1: 100 * 156.25,
    }
    to_utm = Transformer.from_crs(4326, 32617, always_xy=True)
    ring = next(f for f in result["features"] if f["properties"]["clase"] == 2)
    geometry = shape(ring["geometry"])
    assert geometry.is_valid and len(geometry.interiors) == 1
    projected = shapely.transform(geometry, lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))
    assert projected.area == pytest.approx((400 - 25) * 156.25, rel=1e-3)
    longitude, latitude = geometry.exterior.coords[0]
    assert -80 < longitude < -79 and 0.9 < latitude < 1.0


def test_an_empty_map_exports_no_features(tmp_path):
    path = tmp_path / "vacio.tif"
    write_classes(SPEC, np.zeros(SPEC.shape, dtype="uint8"), path, {})
    assert classes_geojson(path, BREAKS, {})["features"] == []


def test_the_export_states_the_model_and_whether_it_was_accepted(gateway, finished, tmp_path):  # noqa: F811
    model_id, result = finished
    store = explainer(gateway, result, tmp_path)
    classified = next(m for m in result["maps"] if m["kind"] == "classes")
    summary = {"target": {"met": False}, "auc": {"mean": 0.6}, "brier": {"mean": 0.3}}

    def select(table, params):
        if table == "models":
            return [{"number": 4, "finished_at": "2026-11-28T00:00:00Z", "summary": summary}]
        return [classified]

    gateway.select = select
    exported = store.classes_geojson(model_id)
    assert exported["metadata"]["modelo_numero"] == 4 and exported["metadata"]["modelo_aceptado"] is False
    assert "NO ACEPTADO" in exported["metadata"]["aviso"]
    area = sum(f["properties"]["area_m2"] for f in exported["features"])
    assert area == pytest.approx(result["summary"]["valid_cells"] * 156.25)
    summary["target"]["met"] = True
    assert "NO ACEPTADO" not in store.classes_geojson(model_id)["metadata"]["aviso"]
    gateway.select = lambda table, params: []
    with pytest.raises(ApiError) as error:
        store.classes_geojson(model_id)
    assert error.value.status == 404


def model_rows(result, summary):
    """Consulta simulada con los archivos y mapas que dejó el entrenamiento."""
    classified = next(m for m in result["maps"] if m["kind"] == "classes")

    def select(table, params):
        if table == "models":
            return [{"number": 4, "finished_at": "2026-11-28T00:00:00Z", "summary": summary}]
        if table == "model_assets":
            return [a for a in result["assets"] if a["kind"] == params["kind"].removeprefix("eq.")]
        return [classified]

    return select


def test_prepared_polygons_are_served_without_touching_the_raster(gateway, finished, tmp_path):  # noqa: F811
    model_id, result = finished
    summary = {"target": {"met": False}, "auc": {"mean": 0.6}, "brier": {"mean": 0.3}}
    store = explainer(gateway, result, tmp_path)
    gateway.select = model_rows(result, summary)
    classified = next(m for m in result["maps"] if m["kind"] == "classes")
    raw = classes_geojson(gateway.root / classified["object_path"], classified["breaks"], {})
    expected = json.loads(json.dumps(raw))
    downloads = []
    original = gateway.download
    gateway.download = lambda *args: (downloads.append(args[1]), original(*args))[1]
    served = store.classes_geojson(model_id)
    assert served["features"] == expected["features"]
    assert served["metadata"]["celda_m2"] == expected["metadata"]["celda_m2"]
    assert served["metadata"]["modelo_numero"] == 4 and "NO ACEPTADO" in served["metadata"]["aviso"]
    assert [path.rsplit("/", 1)[-1] for path in downloads] == ["clases.geojson"]  # el ráster no se descarga
    store.classes_geojson(model_id)
    assert len(downloads) == 1  # la segunda consulta usa el archivo ya verificado


def test_a_model_without_prepared_polygons_still_vectorises_the_raster(gateway, finished, tmp_path):  # noqa: F811
    model_id, result = finished
    result["assets"] = [a for a in result["assets"] if a["kind"] != "class_polygons"]
    store = explainer(gateway, result, tmp_path)
    gateway.select = model_rows(result, {"target": {"met": True}})
    classified = next(m for m in result["maps"] if m["kind"] == "classes")
    served = store.classes_geojson(model_id)
    again = classes_geojson(gateway.root / classified["object_path"], classified["breaks"], {})
    assert json.loads(json.dumps(served["features"])) == json.loads(json.dumps(again["features"]))


def test_altered_prepared_polygons_are_refused(gateway, finished, tmp_path):  # noqa: F811
    model_id, result = finished
    polygons = next(a for a in result["assets"] if a["kind"] == "class_polygons")
    store = explainer(gateway, result, tmp_path)
    gateway.select = model_rows(result, {"target": {"met": True}})
    (gateway.root / polygons["object_path"]).write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    with pytest.raises(ApiError) as error:
        store.classes_geojson(model_id)
    assert error.value.status == 502


def test_export_and_publication_require_their_permissions(settings, gateway):
    from fastapi.testclient import TestClient
    from test_api import ANALYST, VIEWER, Keys, Runner, auth

    from app.auth import TokenVerifier
    from app.main import create_app

    gateway.access = {
        ANALYST: {"permissions": ["layers.read", "layers.publish"]},
        VIEWER: {"permissions": ["layers.read"]},
    }
    app = create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), Runner())
    app.state.model_files.classes_geojson = lambda model: {"type": "FeatureCollection", "features": []}
    client = TestClient(app)
    model = uuid.uuid4()
    assert client.get(f"/v1/models/{model}/geojson").status_code == 401
    assert client.get(f"/v1/models/{model}/geojson", headers=auth(VIEWER)).status_code == 200
    for action in ("publish", "unpublish"):
        url = f"/v1/models/{model}/{action}"
        assert client.post(url).status_code == 401
        assert client.post(url, headers=auth(VIEWER)).status_code == 403
        response = client.post(url, headers=auth(ANALYST))
        assert response.json() == {"model_id": str(model), "published": action == "publish"}
        assert gateway.called(f"{action}_model") == [{"p_actor": ANALYST, "p_model": str(model)}]
    gateway.rpc_errors["publish_model"] = ApiError(409, "conflict", "El modelo no está aceptado.")
    refused = client.post(f"/v1/models/{model}/publish", headers=auth(ANALYST))
    assert refused.status_code == 409 and "no está aceptado" in refused.json()["error"]["message"]
