"""Extremo a extremo de los módulos 3 a 5: entrenar, clasificar y explicar, y consultar lo que se publica.

Un solo entrenamiento alimenta todas las consultas y se comprueba que respondan lo mismo sobre una misma
celda: la explicación por punto, el polígono exportado, el mapa de clases, GetMap, GetFeatureInfo y el
registro de experimentos. Si algún eslabón cambia de criterio (otra clase, otros límites, otro orden de
ejes), esta prueba lo detecta. La base se simula: la regla de aceptación y la publicación son SQL y las
cubren las pruebas de `supabase/tests`.
"""

import json
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
import shapely
from rasterio.io import MemoryFile
from shapely.geometry import Point, shape
from test_modeling import model_context
from test_products import centre

from app import ogc
from app.experiments import experiments
from app.explanations import ModelFiles
from app.geo.classify import CLASSES
from app.geo.variables import CLASS_COLOURS
from app.worker import run_job

CELL_M2 = 12.5 * 12.5


@pytest.fixture
def pipeline(gateway, settings, tmp_path):
    """Modelo entrenado de verdad y una base simulada que responde con lo que el entrenamiento registró."""
    model_id = model_context(gateway, tmp_path)
    assert run_job(model_id, gateway, settings) == "succeeded"
    result = gateway.called("complete_model")[0]["r"]
    classified = next(m for m in result["maps"] if m["kind"] == "classes")
    model = {
        "id": model_id,
        "number": 1,
        "created_at": "2026-12-07T10:00:00Z",
        "finished_at": "2026-12-07T10:05:00Z",
        "is_test_material": True,
        "parameters": {"block_size_m": 500, "buffer_m": 100, "exclusion_m": 100, "repetitions": 2, "seed": 7},
        "summary": result["summary"],
        "processing_info": result["processing_info"],
        "model_inputs": [
            {"role": "flood_inventory", "layer_version_id": "v-inventario"},
            {"role": "waterways", "layer_version_id": "v-cauces"},
        ],
        "model_variables": result["variables"],
    }
    original = gateway.rpc

    def rpc(name, params=None):
        if name == "published_map":
            return {"model_id": model_id, "preview_bounds": classified["preview_bounds"]}
        if name == "published_layers":
            return []
        return original(name, params)

    def select(table, params):
        if table == "models":
            return [model]
        if table == "model_assets":
            return [a for a in result["assets"] if a["kind"] == params["kind"].removeprefix("eq.")]
        if table == "model_variables":
            return result["variables"]
        return [classified]  # maps

    gateway.rpc, gateway.select = rpc, select
    files = ModelFiles(gateway, tmp_path / "cache")
    state = SimpleNamespace(gateway=gateway, model_files=files)
    return SimpleNamespace(id=model_id, result=result, classified=classified, state=state, files=files, model=model)


def first_valid_cell(gateway, classified):
    with rasterio.open(gateway.root / classified["object_path"]) as dataset:
        classes = dataset.read(1)
    rows, columns = np.nonzero(classes)
    middle = len(rows) // 2
    return int(rows[middle]), int(columns[middle]), classes


def test_every_consumer_agrees_on_the_class_of_a_cell(pipeline, gateway):
    row, column, classes = first_valid_cell(gateway, pipeline.classified)
    expected = int(classes[row, column])
    longitude, latitude = centre(row, column)

    # Módulo 4: explicación de la celda.
    explained = pipeline.files.explain(pipeline.id, longitude, latitude)
    assert explained["class"] == expected and explained["class_name"] == CLASSES[expected - 1]

    # Módulo 5: exportación; el polígono que contiene el punto es de la misma clase.
    exported = pipeline.files.classes_geojson(pipeline.id)
    area = sum(f["properties"]["area_m2"] for f in exported["features"])
    assert area == pytest.approx(pipeline.result["summary"]["valid_cells"] * CELL_M2)
    point = Point(longitude, latitude)
    containing = [f for f in exported["features"] if shape(f["geometry"]).intersects(point)]
    assert [f["properties"]["clase"] for f in containing] == [expected]
    accepted = pipeline.result["summary"]["target"]["met"]
    assert exported["metadata"]["modelo_aceptado"] is accepted
    assert ("NO ACEPTADO" in exported["metadata"]["aviso"]) is (not accepted)

    # Módulo 5: WMS sobre un recuadro centrado en el punto.
    layers = ogc.published(pipeline.state)
    assert list(layers) == [ogc.MAP_LAYER]
    view = {
        "version": "1.3.0",
        "crs": "CRS:84",
        "bbox": f"{longitude - 0.001},{latitude - 0.001},{longitude + 0.001},{latitude + 0.001}",
        "width": "100",
        "height": "100",
    }
    drawn = ogc.get_map(pipeline.state, layers, view | {"layers": ogc.MAP_LAYER, "transparent": "TRUE"})
    with MemoryFile(drawn.body) as memory, memory.open() as image:
        pixel = image.read()[:, 50, 50]
    assert pixel[:3].tolist() == CLASS_COLOURS[expected - 1].tolist() and pixel[3] == 255
    info = ogc.get_feature_info(
        pipeline.state,
        layers,
        view | {"query_layers": ogc.MAP_LAYER, "i": "50", "j": "50", "info_format": "application/json"},
    )
    found = json.loads(info.body)["features"]
    assert [f["properties"]["clase"] for f in found] == [expected]
    assert found[0]["properties"]["nombre"] == CLASSES[expected - 1]


def test_cells_outside_the_result_have_no_answer_in_any_consumer(pipeline, gateway):
    with rasterio.open(gateway.root / pipeline.classified["object_path"]) as dataset:
        classes = dataset.read(1)
    rows, columns = np.nonzero(classes == 0)
    assert rows.size  # el río y el agua quedan sin clase
    longitude, latitude = centre(int(rows[0]), int(columns[0]))
    from app.errors import ApiError

    with pytest.raises(ApiError) as error:
        pipeline.files.explain(pipeline.id, longitude, latitude)
    assert error.value.status == 404
    exported = pipeline.files.classes_geojson(pipeline.id)
    point = Point(longitude, latitude)
    assert not [f for f in exported["features"] if shapely.intersects(shape(f["geometry"]), point)]


def test_the_experiment_registry_reflects_the_trained_model(pipeline, gateway):
    rows = experiments(gateway)
    assert len(rows) == 1
    row = rows[0]
    summary = pipeline.result["summary"]
    assert row["id"] == pipeline.id and row["aceptado"] is summary["target"]["met"]
    assert row["auc_media"] == summary["auc"]["mean"] and row["brier_media"] == summary["brier"]["mean"]
    assert row["registros_usados"] == summary["records"]["used"] and row["celdas_validas"] == summary["valid_cells"]
    assert row["variables_incluidas"] == sorted(summary["variables"])
    assert row["semilla"] == 7 and row["lightgbm"] and set(row["entradas"]) == {"flood_inventory", "waterways"}
