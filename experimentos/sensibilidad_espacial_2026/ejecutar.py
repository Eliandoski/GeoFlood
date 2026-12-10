"""Sensibilidad del modelo 3 a 27 registros de ubicación dudosa (ver PLAN.md). Desde la raíz del repositorio:

    python experimentos/sensibilidad_espacial_2026/ejecutar.py
"""

import csv
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts" / "analisis"))

from algoritmos import CODES, DATA, MODEL_DIR, load, modeling  # noqa: E402
from app.geo.classify import CLASSES, class_table, classify, jenks_breaks, write_classes  # noqa: E402
from app.geo.variables import CLASS_HEX, write_variable  # noqa: E402

AUDIT = DATA / "investigacion_2026-12-09" / "coordenadas_historicas_dudosas.csv"
INVENTORY = DATA / "inventario_inundaciones" / "inundaciones_sgr_2010_2023_zona_2026-11-27.geojson"
OSM_NAMES = HERE / "datos" / "barrios_osm.json"
OUT = HERE / "resultados"
CONTROLS = 200
METRICS = ["accuracy", "precision", "recall", "f1", "auc_roc", "auc_pr", "brier"]
COUNTS = ["tp", "fp", "fn", "tn"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def measures(labels, scores) -> dict:
    order = np.argsort(-scores, kind="stable")
    hits = labels[order]
    precision_at = np.cumsum(hits) / np.arange(1, len(hits) + 1)
    predicted = scores >= 0.5
    tp = int((predicted & (labels == 1)).sum())
    fp = int((predicted & (labels == 0)).sum())
    fn = int((~predicted & (labels == 1)).sum())
    tn = int((~predicted & (labels == 0)).sum())
    return {
        "accuracy": (tp + tn) / len(labels),
        "precision": tp / (tp + fp) if tp + fp else float("nan"),
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
        "auc_roc": modeling.auc_roc(labels, scores),
        "auc_pr": float(np.sum(precision_at * hits) / hits.sum()),
        "brier": modeling.brier(labels, scores),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def mean_of(runs: list[dict]) -> dict:
    return {k: float(np.mean([r[k] for r in runs])) for k in METRICS + COUNTS}


class Setup:
    """Celdas, bloques, particiones y variables del modelo 3, iguales para todos los escenarios."""

    def __init__(self):
        self.spec, self.stack, self.valid, self.records = load()
        self.options = modeling.Options()
        self.water = np.zeros(self.spec.shape, dtype=bool)
        self.rows, self.columns = np.nonzero(self.valid)
        self.x, self.y = modeling.cell_xy(self.spec, self.rows, self.columns)
        self.features = np.column_stack([self.stack[c][self.rows, self.columns] for c in CODES])
        self.index = np.full(self.spec.shape, -1)
        self.index[self.rows, self.columns] = np.arange(self.rows.size)
        self.block_of, self.blocks = modeling.spatial_blocks(self.x, self.y, self.options.block_size_m)
        positive = self.positives(self.records)
        self.block_fold = modeling.assign_folds(
            np.bincount(self.block_of[positive], minlength=len(self.blocks)),
            np.bincount(self.block_of, minlength=len(self.blocks)),
            self.options.seed,
        )
        self.fold_of = self.block_fold[self.block_of]
        self.regions, self.variables = [], []
        for fold in range(modeling.FOLDS):
            region = modeling.outside_buffer(
                self.x,
                self.y,
                self.blocks[self.block_fold == fold],
                self.options.block_size_m,
                self.options.buffer_m,
            )
            kept = modeling.select_variables(self.features[region], CODES, self.options.vif_threshold)[0]
            self.regions.append(region)
            self.variables.append([CODES.index(c) for c in kept])

    def positives(self, records) -> np.ndarray:
        mask, _ = modeling.positive_cells(self.spec, self.valid, self.water, records)
        return np.flatnonzero(mask[self.rows, self.columns])

    def candidates(self, records) -> np.ndarray:
        distance = modeling.distance_to_records(self.x, self.y, records)
        return np.flatnonzero(distance > self.options.exclusion_m)

    def draws(self, positive, candidates, extra=()) -> list[np.ndarray]:
        result = []
        for draw in range(self.options.repetitions):
            rng = np.random.default_rng([self.options.seed, draw, *extra])
            chosen = []
            for fold in range(modeling.FOLDS):
                wanted = int((self.fold_of[positive] == fold).sum()) * self.options.negative_ratio
                pool = candidates[self.fold_of[candidates] == fold]
                chosen.append(rng.choice(pool, size=wanted, replace=False))
            result.append(np.sort(np.concatenate(chosen)))
        return result

    def models(self, positive, draws) -> list[list]:
        """Un modelo por sorteo y partición, entrenado fuera de la partición y su franja."""
        result = []
        for draw, negative in enumerate(draws):
            sample = np.concatenate([positive, negative])
            labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
            folds = []
            for fold in range(modeling.FOLDS):
                train = self.regions[fold][sample] & (self.fold_of[sample] != fold)
                use = self.variables[fold]
                folds.append(
                    modeling._train(
                        self.features[np.ix_(sample[train], use)],
                        labels[train],
                        [CODES[i] for i in use],
                        self.options.seed + draw * 10 + fold,
                    )
                )
            result.append(folds)
        return result

    def score(self, folds, cells) -> np.ndarray:
        scores = np.full(cells.size, np.nan)
        for fold in range(modeling.FOLDS):
            test = self.fold_of[cells] == fold
            if test.any():
                use = self.variables[fold]
                scores[test] = modeling._predict(folds[fold], self.features[np.ix_(cells[test], use)])
        return scores

    def evaluate(self, models, positive, negatives) -> list[tuple]:
        result = []
        for folds, negative in zip(models, negatives, strict=True):
            cells = np.concatenate([positive, negative])
            labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
            result.append((cells, labels, self.score(folds, cells)))
        return result


def official(setup: Setup, records) -> dict:
    """El entrenamiento del servidor, con la asignación de particiones de A."""
    original = modeling.assign_folds
    modeling.assign_folds = lambda *args, **kwargs: setup.block_fold
    try:
        return modeling.train_susceptibility(
            setup.spec, setup.stack, setup.valid, setup.water, records, setup.options
        )
    finally:
        modeling.assign_folds = original


# -- Mapas ---------------------------------------------------------------------------------------------------------
def rgb(code: str):
    return tuple(int(code[i : i + 2], 16) for i in (1, 3, 5))


def draw_map(path, setup, image_array, legend, title, marks=()):
    scale = 1
    height, width = setup.spec.shape
    canvas = Image.new("RGB", (width + 300, height + 70), "white")
    canvas.paste(Image.fromarray(image_array, "RGB").resize((width * scale, height * scale)), (0, 60))
    pen = ImageDraw.Draw(canvas)
    big = ImageFont.truetype("arial.ttf", 22)
    small = ImageFont.truetype("arial.ttf", 16)
    pen.text((10, 10), title, fill="black", font=big)
    pen.text((10, 38), "EPSG:32617 · celdas de 12,5 m · norte arriba", fill="#555555", font=small)
    for cell in marks:
        r, c = setup.rows[cell], setup.columns[cell] + 0
        pen.ellipse([c - 7, r + 53, c + 7, r + 67], outline="black", width=3)
    top = 80
    for colour, label in legend:
        pen.rectangle([width + 15, top, width + 39, top + 18], fill=colour, outline="#666666")
        pen.text((width + 48, top), label, fill="black", font=small)
        top += 30
    if len(marks):
        pen.ellipse([width + 20, top, width + 34, top + 14], outline="black", width=3)
        pen.text((width + 48, top - 2), "Celda que deja de ser positiva", fill="black", font=small)
        top += 30
    metres = 1000 / setup.spec.resolution_m
    pen.line([width + 15, top + 30, width + 15 + metres, top + 30], fill="black", width=4)
    pen.text((width + 15, top + 38), "1 km", fill="black", font=small)
    canvas.save(path)


def class_image(setup, classes):
    palette = np.array([(255, 255, 255), *[rgb(h) for h in CLASS_HEX]], dtype="uint8")
    return palette[classes]


# -- Principal -------------------------------------------------------------------------------------------------------
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (HERE / "mapas").mkdir(exist_ok=True)
    setup = Setup()
    spec = setup.spec

    # Fase 1. Auditoría previa
    with AUDIT.open(encoding="utf-8-sig") as handle:
        audit = {int(r["id_registro"]): r for r in csv.DictReader(handle)}
    document = json.loads(INVENTORY.read_text(encoding="utf-8"))
    ids = [int(f["properties"]["id_registro"]) for f in document["features"]]
    assert len(ids) == len(set(ids)) == 123 and len(audit) == 27 and set(audit) <= set(ids)
    keep = np.array([i not in audit for i in ids])
    records_b = [g for g, k in zip(setup.records, keep, strict=True) if k]

    positive_a = setup.positives(setup.records)
    positive_b = setup.positives(records_b)
    lost = np.setdiff1d(positive_a, positive_b)
    assert np.setdiff1d(positive_b, positive_a).size == 0

    audit_rows = []
    cell_of = {}
    for record_id, geometry, feature in zip(ids, setup.records, document["features"], strict=True):
        cell = setup.positives([geometry])
        cell_of[record_id] = int(cell[0]) if cell.size else None
        if record_id not in audit:
            continue
        used = cell.size > 0
        lon, lat = feature["geometry"]["coordinates"]
        audit_rows.append(
            {
                "id_registro": record_id,
                "fecha": audit[record_id]["fecha"],
                "sector": audit[record_id]["sector"],
                "clasificacion": audit[record_id]["clasificacion"],
                "latitud": round(lat, 6),
                "longitud": round(lon, 6),
                "en_celda_utilizable": "sí" if used else "no",
                "fila": int(setup.rows[cell[0]]) if used else "",
                "columna": int(setup.columns[cell[0]]) if used else "",
                "x_utm": float(setup.x[cell[0]]) if used else "",
                "y_utm": float(setup.y[cell[0]]) if used else "",
                "particion": int(setup.fold_of[cell[0]]) if used else "",
                "celda_deja_de_ser_positiva": ("sí" if cell[0] in lost else "no, otro registro la mantiene")
                if used
                else "",
            }
        )
    table(HERE / "identificadores_excluidos.csv", audit_rows)
    usable = sum(r["en_celda_utilizable"] == "sí" for r in audit_rows)
    usable_total = sum(v is not None for v in cell_of.values())

    (HERE / "datos").mkdir(exist_ok=True)
    (HERE / "datos" / "inundaciones_original_copia.geojson").write_bytes(INVENTORY.read_bytes())
    depurado = document | {"features": [f for f, k in zip(document["features"], keep, strict=True) if k]}
    (HERE / "datos" / "inundaciones_depurado.geojson").write_text(
        json.dumps(depurado, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    # Fases 2 y 3. Entrenamiento oficial y predicciones
    results = {"A": official(setup, setup.records), "B": official(setup, records_b)}
    reference = results["A"]["summary"]
    assert abs(reference["auc"]["mean"] - 0.7723) < 5e-4 and abs(reference["brier"]["mean"] - 0.2003) < 5e-4
    with rasterio.open(MODEL_DIR / "modelo" / "probabilidad.tif") as src:
        stored = src.read(1)
    gap = float(np.abs(stored[setup.valid] - results["A"]["probability"][setup.valid]).max())

    candidates = {"A": setup.candidates(setup.records), "B": setup.candidates(records_b)}
    positives = {"A": positive_a, "B": positive_b}
    draws = {k: setup.draws(positives[k], candidates[k]) for k in "AB"}
    models = {k: setup.models(positives[k], draws[k]) for k in "AB"}
    models["B2"] = setup.models(positive_b, setup.draws(positive_b, candidates["A"]))

    own = {k: setup.evaluate(models[k], positives[k], draws[k]) for k in "AB"}
    for k in "AB":
        official_auc = [m["auc"] for m in results[k]["metrics"] if m["scope"] == "pooled"]
        mine = [modeling.auc_roc(labels, scores) for _, labels, scores in own[k]]
        assert np.allclose(official_auc, mine, atol=1e-4), "La evaluación propia no coincide con la oficial"

    common_negatives = setup.draws(positive_b, candidates["A"], extra=(7,))
    common = {k: setup.evaluate(models[k], positive_b, common_negatives) for k in ("A", "B", "B2")}
    runs = {
        f"{name} {k}": [measures(labels, scores) for _, labels, scores in value[k]]
        for name, value in (("propia", own), ("común", common))
        for k in value
    }
    rows = []
    for metric in METRICS + COUNTS:
        row = {"metrica": metric}
        for key, label in (
            ("propia A", "propia_A"),
            ("propia B", "propia_B"),
            ("común A", "comun_A"),
            ("común B", "comun_B"),
            ("común B2", "comun_B2_secundaria"),
        ):
            row[label] = round(mean_of(runs[key])[metric], 4)
        row["comun_B_menos_A"] = round(row["comun_B"] - row["comun_A"], 4)
        difference = [b[metric] - a[metric] for a, b in zip(runs["común A"], runs["común B"], strict=True)]
        row["sorteos_B_mayor"] = int(sum(d > 1e-12 for d in difference))
        row["sorteos_B_menor"] = int(sum(d < -1e-12 for d in difference))
        rows.append(row)
    rows.append(
        {"metrica": "celdas_positivas", "propia_A": positive_a.size, "propia_B": positive_b.size}
        | {"comun_A": positive_b.size, "comun_B": positive_b.size, "comun_B2_secundaria": positive_b.size}
        | {"comun_B_menos_A": 0, "sorteos_B_mayor": "", "sorteos_B_menor": ""}
    )
    rows.append(
        {"metrica": "celdas_negativas_por_sorteo", "propia_A": draws["A"][0].size, "propia_B": draws["B"][0].size}
        | {k: common_negatives[0].size for k in ("comun_A", "comun_B", "comun_B2_secundaria")}
        | {"comun_B_menos_A": 0, "sorteos_B_mayor": "", "sorteos_B_menor": ""}
    )
    table(HERE / "metricas_comparativas.csv", rows)
    auc_difference = np.array(
        [b["auc_roc"] - a["auc_roc"] for a, b in zip(runs["común A"], runs["común B"], strict=True)]
    )

    # Control: quitar 6 celdas positivas cualesquiera
    rng = np.random.default_rng(2026)
    control = []
    for number in range(CONTROLS):
        removed = rng.choice(positive_a, size=lost.size, replace=False)
        gone = set(removed.tolist())
        left = np.setdiff1d(positive_a, removed)
        remaining_records = [g for i, g in zip(ids, setup.records, strict=True) if cell_of[i] not in gone]
        trained = setup.models(left, setup.draws(left, setup.candidates(remaining_records)))
        negatives = setup.draws(left, candidates["A"], extra=(7,))
        before = [modeling.auc_roc(lab, s) for _, lab, s in setup.evaluate(models["A"], left, negatives)]
        after = [modeling.auc_roc(lab, s) for _, lab, s in setup.evaluate(trained, left, negatives)]
        control.append({"replica": number, "diferencia_auc": float(np.mean(np.subtract(after, before)))})
        if (number + 1) % 50 == 0:
            print(f"control {number + 1} de {CONTROLS}", flush=True)
    table(HERE / "control_aleatorio.csv", control)
    random_difference = np.array([c["diferencia_auc"] for c in control])

    # Resultados por partición y por bloque
    folds_rows, block_rows = [], []
    for scenario in "AB":
        pooled_cells = np.concatenate([c for c, _, _ in own[scenario]])
        pooled_labels = np.concatenate([lab for _, lab, _ in own[scenario]])
        pooled_scores = np.concatenate([s for _, _, s in own[scenario]])
        for fold in range(modeling.FOLDS):
            for kind, source in (("propia", own), ("comun", common)):
                values = []
                for cells, labels, scores in source[scenario]:
                    mask = setup.fold_of[cells] == fold
                    values.append(measures(labels[mask], scores[mask]))
                folds_rows.append(
                    {"escenario": scenario, "evaluacion": kind, "particion": fold}
                    | {"positivas": values[0]["tp"] + values[0]["fn"]}
                    | {k: round(v, 4) for k, v in mean_of(values).items()}
                )
        for block, (bx, by) in enumerate(setup.blocks):
            mask = setup.block_of[pooled_cells] == block
            if not mask.any():
                continue
            labels, scores = pooled_labels[mask], pooled_scores[mask]
            predicted = scores >= 0.5
            both = 0 < labels.sum() < labels.size
            block_rows.append(
                {
                    "escenario": scenario,
                    "bloque_x_km": int(bx),
                    "bloque_y_km": int(by),
                    "particion": int(setup.block_fold[block]),
                    "positivas": int((setup.block_of[positives[scenario]] == block).sum()),
                    "tp_10_sorteos": int((predicted & (labels == 1)).sum()),
                    "fn_10_sorteos": int((~predicted & (labels == 1)).sum()),
                    "fp_10_sorteos": int((predicted & (labels == 0)).sum()),
                    "tn_10_sorteos": int((~predicted & (labels == 0)).sum()),
                    "auc": round(modeling.auc_roc(labels, scores), 4) if both else "no calculable: una sola clase",
                }
            )
    table(HERE / "resultados_por_particion.csv", folds_rows)
    table(HERE / "resultados_por_bloque.csv", block_rows)

    # Fase 5. Mapas con los cortes de A
    probability = {k: results[k]["probability"] for k in "AB"}
    breaks, _ = jenks_breaks(probability["A"][setup.valid])
    own_breaks_b, _ = jenks_breaks(probability["B"][setup.valid])
    classes = {k: classify(probability[k], setup.valid, breaks) for k in "AB"}
    classes_own_b = classify(probability["B"], setup.valid, own_breaks_b)
    with rasterio.open(MODEL_DIR / "modelo" / "clases.tif") as src:
        same_classes = float((src.read(1)[setup.valid] == classes["A"][setup.valid]).mean())
    jenks_rows = []
    cell_area = spec.resolution_m**2
    for label, values, cuts in (
        ("A", classes["A"], breaks),
        ("B con cortes de A", classes["B"], breaks),
        ("B con cortes propios", classes_own_b, own_breaks_b),
    ):
        jenks_rows += [{"escenario": label} | row for row in class_table(values, cuts, cell_area)]
    table(HERE / "distribucion_jenks.csv", jenks_rows)

    for k in "AB":
        folder = OUT / f"escenario_{k}"
        folder.mkdir(exist_ok=True)
        write_variable(spec, probability[k], folder / "probabilidad.tif", {"GEOFLOOD_EXPERIMENT": k})
        write_classes(spec, classes[k], folder / "clases_cortes_A.tif", {"GEOFLOOD_EXPERIMENT": k})
        (folder / "resumen.json").write_text(
            json.dumps(
                {
                    "resumen": results[k]["summary"],
                    "metricas": results[k]["metrics"],
                    "variables": results[k]["variables"],
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        (folder / "modelos.json").write_text(json.dumps(results[k]["models"]), encoding="utf-8")
        table(
            folder / "predicciones_validacion.csv",
            [
                {"sorteo": d, "fila": int(setup.rows[c]), "columna": int(setup.columns[c])}
                | {"particion": int(setup.fold_of[c]), "inundada": int(lab), "puntuacion": round(float(s), 6)}
                for d, (cells, labels, scores) in enumerate(own[k])
                for c, lab, s in zip(cells, labels, scores, strict=True)
            ],
        )

    change = np.where(setup.valid, classes["B"].astype(int) - classes["A"].astype(int), 0)
    write_variable(
        spec,
        np.where(setup.valid, probability["B"] - probability["A"], -9999).astype("float32"),
        OUT / "diferencia_probabilidad_B_menos_A.tif",
        {"GEOFLOOD_EXPERIMENT": "B-A"},
    )
    legend = [(rgb(h), name) for h, name in zip(CLASS_HEX, CLASSES, strict=True)]
    draw_map(HERE / "mapas" / "escenario_A.png", setup, class_image(setup, classes["A"]), legend, "A: modelo original")
    draw_map(
        HERE / "mapas" / "escenario_B.png",
        setup,
        class_image(setup, classes["B"]),
        legend,
        "B: sin 27 registros dudosos",
        lost,
    )
    colours = {-2: (33, 102, 172), -1: (146, 197, 222), 0: (217, 217, 217), 1: (244, 165, 130), 2: (178, 24, 43)}
    picture = np.full((*spec.shape, 3), 255, dtype="uint8")
    for step, colour in colours.items():
        picture[setup.valid & (np.clip(change, -2, 2) == step)] = colour
    names = ["Baja 2 o más clases", "Baja 1 clase", "Sin cambio", "Sube 1 clase", "Sube 2 o más clases"]
    draw_map(
        HERE / "mapas" / "diferencias_B_menos_A.png",
        setup,
        picture,
        [(colours[s], n) for s, n in zip(colours, names, strict=True)],
        "Cambio de categoría (B frente a A)",
        lost,
    )

    transitions = [
        {"clase_A": CLASSES[i]} | {f"B_{CLASSES[j]}": int(((classes["A"] == i + 1) & (classes["B"] == j + 1)).sum())
                                   for j in range(5)}
        for i in range(5)
    ]
    table(HERE / "matriz_de_cambio_de_clase.csv", transitions)

    # Zonas contiguas que cambian de clase, con el barrio más cercano de OpenStreetMap
    barrios = json.loads(OSM_NAMES.read_text(encoding="utf-8"))
    places = gpd.GeoSeries([shapely.Point(b["lon"], b["lat"]) for b in barrios], crs=4326).to_crs(spec.epsg)
    px, py = places.x.to_numpy(), places.y.to_numpy()
    zones = []
    for direction, mask in (("sube", change > 0), ("baja", change < 0)):
        labelled, count = ndimage.label(mask, structure=np.ones((3, 3)))
        for number in range(1, count + 1):
            r, c = np.nonzero(labelled == number)
            if r.size * cell_area < 20_000:
                continue
            cx = float(spec.xmin + (c.mean() + 0.5) * spec.resolution_m)
            cy = float(spec.ymax - (r.mean() + 0.5) * spec.resolution_m)
            nearest = int(np.argmin(np.hypot(px - cx, py - cy)))
            to_lost = float(np.hypot(setup.x[lost] - cx, setup.y[lost] - cy).min())
            zones.append(
                {
                    "sentido": direction,
                    "hectareas": round(r.size * cell_area / 1e4, 1),
                    "barrio_mas_cercano": barrios[nearest]["name"],
                    "distancia_al_barrio_m": round(float(np.hypot(px[nearest] - cx, py[nearest] - cy))),
                    "distancia_a_celda_retirada_m": round(to_lost),
                    "x_utm": round(cx),
                    "y_utm": round(cy),
                }
            )
    zones.sort(key=lambda z: -z["hectareas"])
    table(HERE / "zonas_que_cambian.csv", zones)

    summary = {
        "registros": {"A": len(setup.records), "B": len(records_b)},
        "registros_utilizables": {"A": usable_total, "excluidos_utilizables": usable, "B": usable_total - usable},
        "celdas_positivas": {"A": int(positive_a.size), "B": int(positive_b.size), "perdidas": int(lost.size)},
        "celdas_candidatas_a_negativa": {k: int(candidates[k].size) for k in "AB"},
        "positivas_por_particion": {
            k: np.bincount(setup.fold_of[positives[k]], minlength=5).tolist() for k in "AB"
        },
        "bloques_con_positivas": {k: int(np.unique(setup.block_of[positives[k]]).size) for k in "AB"},
        "reproduccion": {"diferencia_maxima_probabilidad": gap, "clases_iguales_a_las_guardadas": same_classes},
        "evaluacion_propia": {k: mean_of(runs[f"propia {k}"]) for k in "AB"},
        "evaluacion_comun": {k: mean_of(runs[f"común {k}"]) for k in ("A", "B", "B2")},
        "brier_oficial": {k: results[k]["summary"]["brier"]["mean"] for k in "AB"},
        "decision": {
            "diferencia_auc": float(auc_difference.mean()),
            "sorteos_B_mayor": int((auc_difference > 0).sum()),
            "sensible": bool(
                abs(auc_difference.mean()) > 0.03
                and max((auc_difference > 0).sum(), (auc_difference < 0).sum()) >= 8
            ),
        },
        "control": {
            "media": float(random_difference.mean()),
            "p2_5": float(np.percentile(random_difference, 2.5)),
            "p97_5": float(np.percentile(random_difference, 97.5)),
            "porcentaje_de_replicas_por_debajo": float((random_difference < auc_difference.mean()).mean() * 100),
        },
        "cortes_jenks": {"A": breaks, "B_propios": own_breaks_b},
        "cambio_de_clase": {
            "celdas_validas": int(setup.valid.sum()),
            "suben": int((change > 0).sum()),
            "bajan": int((change < 0).sum()),
            "dos_o_mas": int((np.abs(change) >= 2).sum()),
            "con_cortes_propios_de_B": int((classes_own_b != classes["A"])[setup.valid].sum()),
        },
        "diferencia_probabilidad": {
            "media_absoluta": float(np.abs(probability["B"] - probability["A"])[setup.valid].mean()),
            "p95_absoluta": float(np.percentile(np.abs(probability["B"] - probability["A"])[setup.valid], 95)),
            "correlacion": float(np.corrcoef(probability["A"][setup.valid], probability["B"][setup.valid])[0, 1]),
        },
    }
    (HERE / "resumen.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "configuracion.json").write_text(
        json.dumps(
            {
                "fecha": "2026-12-09",
                "opciones": vars(setup.options),
                "lightgbm": modeling.PROFILES["standard"] | {"rondas": modeling.ROUNDS},
                "variables": CODES,
                "bloque_a_particion": setup.block_fold.tolist(),
                "replicas_de_control": CONTROLS,
                "entradas_sha256": {
                    "inventario": sha(INVENTORY),
                    "auditoria": sha(AUDIT),
                    **{c: sha(MODEL_DIR / "variables" / f"{c}.tif") for c in CODES},
                },
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
