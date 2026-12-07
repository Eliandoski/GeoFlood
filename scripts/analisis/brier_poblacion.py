"""Brier a la prevalencia de la población para los perfiles «standard» y «regularized» (descriptivo).

Es una métrica adicional (docs/mejora-del-modelo.md, sección 13): no decide la aceptación del modelo.
Usa los mismos datos locales que `algoritmos.py`. Desde la raíz:

    python scripts/analisis/brier_poblacion.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from algoritmos import load
from app.geo import modeling


def main() -> None:
    spec, stack, valid, records = load()
    water = np.zeros(spec.shape, dtype=bool)
    for profile in modeling.PROFILES:
        summary = modeling.train_susceptibility(
            spec, stack, valid, water, records, modeling.Options(profile=profile)
        )["summary"]
        p = summary["population_brier"]
        print(
            f"{profile}: AUC {summary['auc']['mean']} · Brier de la muestra {summary['brier']['mean']} "
            f"(sin información {summary['brier_baseline']})"
        )
        print(
            f"   prevalencia de la población {p['prevalence']:.6f} · Brier de la población {p['brier']['mean']:.6f} "
            f"({p['brier']['min']:.6f} a {p['brier']['max']:.6f}) · referencia sin información {p['reference']:.6f} "
            f"· habilidad {p['skill']['mean']:.3f} ({p['skill']['min']:.3f} a {p['skill']['max']:.3f})",
            flush=True,
        )


if __name__ == "__main__":
    main()
