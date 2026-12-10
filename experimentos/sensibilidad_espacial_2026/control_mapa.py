"""Añadido DESPUÉS de ver los resultados: ¿cuánto cambia el mapa sin quitar los registros dudosos?

Dos referencias, con el modelo final y los cortes de Jenks de A: (1) los mismos datos con otro sorteo de celdas
negativas y (2) quitar 6 celdas positivas al azar. Descriptivo; no cambia el criterio del plan.

    python experimentos/sensibilidad_espacial_2026/control_mapa.py
"""

import csv
import json

import numpy as np
import rasterio
from ejecutar import CODES, HERE, OUT, Setup, classify, modeling

REPLICAS = 20


def final_probability(setup, positive, draws, seed):
    use = [CODES.index(c) for c in modeling.select_variables(setup.features, CODES, 5.0)[0]]
    everything = setup.features[:, use]
    total = np.zeros(setup.rows.size)
    for draw, negative in enumerate(draws):
        sample = np.concatenate([positive, negative])
        labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
        booster = modeling._train(everything[sample], labels, [CODES[i] for i in use], seed + draw)
        for start in range(0, setup.rows.size, 50_000):
            total[start : start + 50_000] += modeling._predict(booster, everything[start : start + 50_000])
    return np.clip(total / len(draws), 0, 1).astype("float32")


def main():
    setup = Setup()
    breaks = json.loads((HERE / "resumen.json").read_text(encoding="utf-8"))["cortes_jenks"]["A"]
    positive = setup.positives(setup.records)
    candidates = setup.candidates(setup.records)
    with rasterio.open(OUT / "escenario_A" / "probabilidad.tif") as src:
        stored = src.read(1)[setup.rows, setup.columns]
    again = final_probability(setup, positive, setup.draws(positive, candidates), setup.options.seed)
    assert np.abs(again - stored).max() < 1e-6, "No reproduce el mapa de A"

    def classes(values):
        grid = np.zeros(setup.spec.shape, dtype="float32")
        grid[setup.rows, setup.columns] = values
        return classify(grid, setup.valid, breaks)[setup.rows, setup.columns].astype(int)

    base = classes(stored)
    rng = np.random.default_rng(2026)
    rows = []
    for number in range(REPLICAS):
        for kind in ("otro sorteo de negativas", "6 celdas al azar"):
            if kind.startswith("otro"):
                draws = setup.draws(positive, candidates, extra=(100 + number,))
                values = final_probability(setup, positive, draws, setup.options.seed)
            else:
                removed = rng.choice(positive, size=6, replace=False)
                left = np.setdiff1d(positive, removed)
                values = final_probability(setup, left, setup.draws(left, candidates), setup.options.seed)
            change = classes(values) - base
            rows.append(
                {
                    "referencia": kind,
                    "replica": number,
                    "pct_celdas_que_cambian_de_clase": float((change != 0).mean() * 100),
                    "pct_celdas_dos_o_mas": float((np.abs(change) >= 2).mean() * 100),
                    "diferencia_media_absoluta": float(np.abs(values - stored).mean()),
                }
            )
        print(f"réplica {number + 1} de {REPLICAS}", flush=True)
    with (HERE / "control_mapa.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for kind in ("otro sorteo de negativas", "6 celdas al azar"):
        own = [r for r in rows if r["referencia"] == kind]
        for key in list(rows[0])[2:]:
            v = np.array([r[key] for r in own])
            print(f"{kind} · {key}: media {v.mean():.3f} (de {v.min():.3f} a {v.max():.3f})")


if __name__ == "__main__":
    main()
