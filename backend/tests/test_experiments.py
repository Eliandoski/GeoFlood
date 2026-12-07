"""Registro de experimentos: una fila por modelo, en JSON y CSV, con los mismos permisos de lectura."""

import csv
import io

from app.experiments import HEADER, experiments, flatten, to_csv

MODEL = {
    "id": "00919635-aa15-4028-bd47-904b67a6a60c",
    "number": 3,
    "created_at": "2026-12-02T10:00:00Z",
    "finished_at": "2026-12-02T10:09:00Z",
    "is_test_material": False,
    "parameters": {
        "seed": 42,
        "buffer_m": 250,
        "exclusion_m": 200,
        "repetitions": 10,
        "block_size_m": 1000,
        "vif_threshold": 5,
        "negative_ratio": 1,
    },
    "summary": {
        "auc": {"mean": 0.7723, "std": 0.0284, "min": 0.719, "max": 0.8232},
        "brier": {"mean": 0.2003, "std": 0.0152},
        "population_brier": {"brier": {"mean": 0.0004}, "skill": {"mean": 0.35}},
        "profile": "standard",
        "records": {"used": 92, "records": 123},
        "valid_cells": 245644,
        "target": {"met": False},
    },
    "processing_info": {"software": {"geoflood": "0.9.0", "lightgbm": "4.7.0"}, "seconds": 540.2},
    "model_inputs": [
        {"role": "waterways", "layer_version_id": "v-cauces"},
        {"role": "flood_inventory", "layer_version_id": "v-inventario"},
    ],
    "model_variables": [
        {"code": "elevacion", "included": True, "vif": 3.03, "reason": None},
        {"code": "ndbi", "included": False, "vif": 9.63, "reason": "collinear"},
        {"code": "dist_vias", "included": True, "vif": 1.59, "reason": None},
    ],
}


def test_a_model_becomes_one_flat_comparable_row():
    row = flatten(MODEL)
    assert set(row) == set(HEADER)
    assert (row["numero"], row["aceptado"], row["auc_media"], row["brier_media"]) == (3, False, 0.7723, 0.2003)
    assert (row["registros_usados"], row["registros_totales"], row["celdas_validas"]) == (92, 123, 245644)
    assert (row["brier_poblacion"], row["habilidad_brier"], row["perfil"]) == (0.0004, 0.35, "standard")
    assert (row["semilla"], row["bloque_m"], row["franja_m"], row["exclusion_m"]) == (42, 1000, 250, 200)
    assert row["variables_incluidas"] == ["dist_vias", "elevacion"]
    assert row["variables_excluidas"] == ["ndbi (collinear)"]
    assert row["entradas"] == {"flood_inventory": "v-inventario", "waterways": "v-cauces"}
    assert (row["geoflood"], row["lightgbm"], row["segundos"]) == ("0.9.0", "4.7.0", 540.2)


def test_a_model_with_missing_parts_does_not_break_the_registry():
    row = flatten({"id": "x", "summary": {}, "parameters": None, "processing_info": None})
    assert row["auc_media"] is None and row["aceptado"] is False
    assert row["variables_incluidas"] == [] and row["entradas"] == {}


def test_the_csv_has_one_line_per_model_and_cannot_run_formulas():
    hostile = MODEL | {"id": "=HYPERLINK(1)"}
    text = to_csv([flatten(MODEL), flatten(hostile)])
    assert text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text.removeprefix("﻿"))))
    assert tuple(rows[0]) == HEADER and len(rows) == 3
    first = dict(zip(HEADER, rows[1], strict=True))
    assert first["auc_media"] == "0.7723" and first["variables_incluidas"] == "dist_vias; elevacion"
    assert first["entradas"] == "flood_inventory=v-inventario; waterways=v-cauces"
    assert dict(zip(HEADER, rows[2], strict=True))["id"] == "'=HYPERLINK(1)"


def test_only_finished_models_are_requested_newest_first(gateway):
    asked = []

    def select(table, params):
        asked.append((table, params))
        return [MODEL]

    gateway.select = select
    assert [r["numero"] for r in experiments(gateway)] == [3]
    table, params = asked[0]
    assert table == "models" and params["status"] == "eq.succeeded" and params["order"] == "created_at.desc"


def test_the_registry_is_served_to_readers_only(settings, gateway):
    from fastapi.testclient import TestClient
    from test_api import VIEWER, Keys, Runner, auth

    from app.auth import TokenVerifier
    from app.main import create_app

    gateway.access = {VIEWER: {"permissions": ["layers.read"]}}
    gateway.select = lambda table, params: [MODEL]
    client = TestClient(create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), Runner()))
    assert client.get("/v1/experiments").status_code == 401
    body = client.get("/v1/experiments", headers=auth(VIEWER)).json()
    assert body["count"] == 1 and body["experiments"][0]["auc_media"] == 0.7723
    exported = client.get("/v1/experiments?format=csv", headers=auth(VIEWER))
    assert exported.headers["content-type"].startswith("text/csv")
    assert "attachment" in exported.headers["content-disposition"]
    assert client.get("/v1/experiments?format=xml", headers=auth(VIEWER)).status_code == 422
