"""RNF-CAL-007 · Registro de experimentos: una fila por modelo entrenado, para compararlos.

No hay datos nuevos: todo sale de lo que el entrenamiento ya registra en la base (parámetros, semilla,
entradas, métricas, variables y versiones de software). Esta vista los junta para responder qué cambió
entre un modelo y otro y cuánto cambió el resultado. Sustituye, a escala de este proyecto, a un servidor
MLflow o a DVC, que exigirían un servicio y un almacenamiento propios.
"""

import csv
import io

MODEL_COLUMNS = (
    "id,number,created_at,finished_at,is_test_material,parameters,summary,processing_info,"
    "model_inputs(role,layer_version_id),model_variables(code,included,vif,reason)"
)
MAX_MODELS = 200

# Columnas del archivo CSV, en este orden.
HEADER = (
    "numero",
    "id",
    "terminado",
    "aceptado",
    "material_de_prueba",
    "auc_media",
    "auc_desviacion",
    "auc_minimo",
    "auc_maximo",
    "brier_media",
    "brier_desviacion",
    "brier_poblacion",
    "habilidad_brier",
    "registros_usados",
    "registros_totales",
    "celdas_validas",
    "semilla",
    "bloque_m",
    "franja_m",
    "exclusion_m",
    "razon_negativos",
    "repeticiones",
    "umbral_vif",
    "variables_incluidas",
    "variables_excluidas",
    "entradas",
    "perfil",
    "geoflood",
    "lightgbm",
    "segundos",
)


def _spread(summary: dict, name: str) -> dict:
    return summary.get(name) or {}


def flatten(model: dict) -> dict:
    """Una fila plana a partir de un modelo con sus entradas y variables."""
    summary = model.get("summary") or {}
    parameters = model.get("parameters") or {}
    info = model.get("processing_info") or {}
    software = info.get("software") or {}
    records = summary.get("records") or {}
    variables = model.get("model_variables") or []
    inputs = sorted(model.get("model_inputs") or [], key=lambda item: item["role"])
    auc, brier = _spread(summary, "auc"), _spread(summary, "brier")
    return {
        "numero": model.get("number"),
        "id": model["id"],
        "terminado": model.get("finished_at"),
        "aceptado": bool((summary.get("target") or {}).get("met")),
        "material_de_prueba": bool(model.get("is_test_material")),
        "auc_media": auc.get("mean"),
        "auc_desviacion": auc.get("std"),
        "auc_minimo": auc.get("min"),
        "auc_maximo": auc.get("max"),
        "brier_media": brier.get("mean"),
        "brier_desviacion": brier.get("std"),
        "brier_poblacion": _spread(_spread(summary, "population_brier"), "brier").get("mean"),
        "habilidad_brier": _spread(_spread(summary, "population_brier"), "skill").get("mean"),
        "registros_usados": records.get("used"),
        "registros_totales": records.get("records"),
        "celdas_validas": summary.get("valid_cells"),
        "semilla": parameters.get("seed"),
        "bloque_m": parameters.get("block_size_m"),
        "franja_m": parameters.get("buffer_m"),
        "exclusion_m": parameters.get("exclusion_m"),
        "razon_negativos": parameters.get("negative_ratio"),
        "repeticiones": parameters.get("repetitions"),
        "umbral_vif": parameters.get("vif_threshold"),
        "variables_incluidas": sorted(v["code"] for v in variables if v.get("included")),
        "variables_excluidas": sorted(
            f"{v['code']} ({v['reason']})" if v.get("reason") else v["code"] for v in variables if not v.get("included")
        ),
        "entradas": {item["role"]: item["layer_version_id"] for item in inputs},
        "perfil": summary.get("profile"),
        "geoflood": software.get("geoflood"),
        "lightgbm": software.get("lightgbm"),
        "segundos": info.get("seconds"),
    }


def experiments(gateway) -> list:
    """Modelos terminados, del más reciente al más antiguo."""
    models = gateway.select(
        "models",
        {
            "status": "eq.succeeded",
            "order": "created_at.desc",
            "limit": str(MAX_MODELS),
            "select": MODEL_COLUMNS,
        },
    )
    return [flatten(model) for model in models]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(item) for item in value)
    if isinstance(value, dict):
        return "; ".join(f"{key}={item}" for key, item in value.items())
    return str(value)


def to_csv(rows: list) -> str:
    """CSV con BOM para que Excel respete los acentos; una celda nunca empieza con una fórmula."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    for row in rows:
        cells = []
        for name in HEADER:
            text = _cell(row[name])
            cells.append(_safe(text) if isinstance(row[name], str) else text)
        writer.writerow(cells)
    return "﻿" + out.getvalue()


def _safe(text: str) -> str:
    # Evita que una hoja de cálculo interprete como fórmula un texto que empieza con estos caracteres.
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text
