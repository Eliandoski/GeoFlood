"""RF-010 · Contribuciones SHAP de cada variable en cada celda.

Se usa el algoritmo TreeSHAP que LightGBM trae incorporado (`pred_contrib`). Para que sea viable en un
servidor pequeño se aprovecha que las contribuciones de un árbol dependen solo de qué lado toma la celda
en cada uno de sus nodos: con árboles de 7 hojas hay como mucho 64 combinaciones. Cada combinación se
calcula una vez con LightGBM y se copia a todas las celdas que la comparten. El resultado es el mismo que
el cálculo directo, y se comprueba en una muestra de cada ejecución.

Las contribuciones están en escala de log-odds, la puntuación interna del modelo: una positiva sube la
susceptibilidad de esa celda y una negativa la baja. Con varios modelos se promedian, así que explican la
puntuación media; la probabilidad del mapa es el promedio de las probabilidades, cercana pero no idéntica.
Explican cómo decide el modelo, no demuestran que una variable cause inundaciones.
"""

from collections.abc import Callable

import numpy as np

from .common import ValidationFailure

CHECK_CELLS = 500
TOLERANCE = 1e-6
MAX_SPLITS = 16
DEPENDENCE_GROUPS = 10


def _splits(node: dict) -> list[tuple[int, float]]:
    if "split_feature" not in node:
        return []
    if node["decision_type"] != "<=":
        raise ValueError("Solo se admiten divisiones numéricas")
    own = [(int(node["split_feature"]), float(node["threshold"]))]
    return own + _splits(node["left_child"]) + _splits(node["right_child"])


def _add_tree(total: np.ndarray, booster, columns: np.ndarray, tree: int, splits: list) -> None:
    """Suma a `total` (variables + 1 × celdas) las contribuciones de un árbol."""
    if len(splits) > MAX_SPLITS:
        raise ValueError("Árbol demasiado grande para agrupar sus combinaciones")
    cells = columns.shape[1]
    pattern = np.zeros(cells, dtype="uint16")
    for bit, (variable, threshold) in enumerate(splits):
        pattern |= (columns[variable] <= threshold).astype("uint16") << bit
    # Una celda representante de cada combinación presente (la primera).
    representative = np.full(1 << len(splits), -1, dtype="int64")
    representative[pattern[::-1]] = np.arange(cells - 1, -1, -1)
    present = np.flatnonzero(representative >= 0)
    sample = columns[:, representative[present]].T
    table = np.zeros((total.shape[0], representative.size))
    table[:, present] = booster.predict(
        sample, pred_contrib=True, start_iteration=tree, num_iteration=1, num_threads=1
    ).T
    # Solo cambian las variables que el árbol usa; el valor esperado es el mismo para todas las celdas.
    for variable in {variable for variable, _ in splits}:
        total[variable] += table[variable].take(pattern)
    total[-1] += table[-1, present[0]]


def contributions(
    models: list[str], features: np.ndarray, seed: int = 0, progress: Callable[[str], None] = lambda _: None
) -> dict:
    """Contribuciones medias de los modelos. `features` no admite valores faltantes.

    Devuelve `values` (celdas × variables), `base` (puntuación esperada) y las comprobaciones de consistencia.
    """
    import lightgbm as lgb

    if not np.isfinite(features).all():
        raise ValueError("Las variables tienen valores faltantes")
    boosters = [lgb.Booster(model_str=text) for text in models]
    columns = np.ascontiguousarray(features.T)
    total = np.zeros((features.shape[1] + 1, len(features)))
    for number, booster in enumerate(boosters, start=1):
        for tree, info in enumerate(booster.dump_model()["tree_info"]):
            _add_tree(total, booster, columns, tree, _splits(info["tree_structure"]))
        progress(f"explicación: modelo {number} de {len(boosters)}")
    total = total.T / len(boosters)

    # Consistencia con el modelo: igual que el cálculo directo y la suma reproduce la puntuación.
    chosen = np.random.default_rng(seed).choice(len(features), size=min(CHECK_CELLS, len(features)), replace=False)
    sample = features[chosen]
    direct = sum(b.predict(sample, pred_contrib=True, num_threads=1) for b in boosters) / len(boosters)
    score = sum(b.predict(sample, raw_score=True, num_threads=1) for b in boosters) / len(boosters)
    difference = float(np.abs(total[chosen] - direct).max())
    additivity = float(np.abs(total[chosen].sum(axis=1) - score).max())
    if max(difference, additivity) > TOLERANCE:
        raise ValidationFailure("inconsistent_explanation", "La explicación no coincide con el modelo.")
    return {
        "values": total[:, :-1],
        "base": float(total[0, -1]),
        "checks": {
            "cells": int(len(chosen)),
            "max_difference_with_direct": difference,
            "max_additivity_error": additivity,
        },
    }


def summarize(codes: list[str], features: np.ndarray, values: np.ndarray) -> list[dict]:
    """Importancia global de cada variable y cómo cambia su contribución según su valor."""
    magnitude = np.abs(values).mean(axis=0)
    total = float(magnitude.sum())
    result = []
    for position, code in enumerate(codes):
        raw, effect = features[:, position], values[:, position]
        # Grupos con parecido número de celdas; los valores muy repetidos reducen la cantidad de grupos.
        edges = np.unique(np.quantile(raw, np.linspace(0, 1, DEPENDENCE_GROUPS + 1)))
        group = np.clip(np.searchsorted(edges, raw, side="left") - 1, 0, max(len(edges) - 2, 0))
        dependence = []
        for index in np.unique(group):
            inside = group == index
            dependence.append(
                {
                    "from": round(float(raw[inside].min()), 4),
                    "to": round(float(raw[inside].max()), 4),
                    "contribution": round(float(effect[inside].mean()), 5),
                    "cells": int(inside.sum()),
                }
            )
        result.append(
            {
                "code": code,
                "mean_abs": round(float(magnitude[position]), 5),
                "mean": round(float(effect.mean()), 5),
                "share": round(float(magnitude[position] / total), 4) if total else 0.0,
                "dependence": dependence,
            }
        )
    return sorted(result, key=lambda item: -item["mean_abs"])
