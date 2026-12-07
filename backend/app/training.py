"""Trabajo de los módulos 3 y 4: entrena el modelo, genera sus mapas y explicación y registra todo."""

import csv
import json
import logging
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio

from . import __version__
from .config import Settings
from .geo.common import TEST_TAG, ValidationFailure, issue, sha256_file
from .geo.grid import GridSpec, perimeter_from_geojson, perimeter_mask
from .geo.modeling import (
    FOLDS,
    PARAMS,
    ROUNDS,
    Options,
    acceptance,
    train_susceptibility,
    water_from_polygons,
    water_from_raster,
)
from .geo.variables import statistics, write_preview, write_variable
from .products import build_products
from .versions import native_versions

log = logging.getLogger("geoflood.training")

# Perfil de hiperparámetros de los modelos nuevos (docs/mejora-del-modelo.md, sección 13). Los modelos anteriores
# usaron «standard»; cada modelo guarda en su resumen el perfil y los valores con que se entrenó.
PRODUCTION_PROFILE = "regularized"


def read_variable(path: Path, spec: GridSpec, code: str) -> np.ndarray:
    with rasterio.open(path, driver="GTiff") as src:
        if (src.height, src.width) != spec.shape or not src.transform.almost_equals(spec.transform):
            raise ValidationFailure("grid_mismatch", f"La variable «{code}» no está alineada con la cuadrícula.")
        values = src.read(1)
        values = np.where(values == src.nodata, np.nan, values)
    return values


def run_training(context: dict, gateway, settings: Settings, workdir: Path) -> str:
    model, grid = context["model"], context["grid"]
    bucket = settings.storage_bucket
    uploaded: list[str] = []
    started = time.perf_counter()

    def fetch(asset: dict, name: str) -> Path:
        destination = workdir / name
        gateway.download(asset["bucket"], asset["object_path"], destination, settings.max_upload_bytes * 4)
        if sha256_file(destination) != asset["sha256"]:
            raise ValidationFailure("integrity", "Un archivo de entrada no coincide con el registrado (SHA-256).")
        return destination

    def store(local: Path, content_type: str) -> dict:
        path = f"models/{model['id']}/{local.name}"
        gateway.upload(bucket, path, local, content_type)
        uploaded.append(path)
        return {
            "bucket": bucket,
            "object_path": path,
            "size_bytes": local.stat().st_size,
            "sha256": sha256_file(local),
        }

    try:
        parameters = model["parameters"]
        options = Options(
            **{k: parameters[k] for k in Options.__dataclass_fields__ if k in parameters and k != "profile"},
            profile=PRODUCTION_PROFILE,
        )
        spec = GridSpec.from_record(grid)
        mask = perimeter_mask(spec, perimeter_from_geojson(grid["perimeter"], spec.epsg))
        warnings, inputs = [], []

        stack, described = {}, {}
        for item in context["variables"]:
            code = item["code"]
            stack[code] = read_variable(fetch(item, f"{code}.tif"), spec, code)
            described[code] = {"name": item["name"], "unit": item["unit"]}
            inputs.append({"role": "variable", "code": code, "sha256": item["sha256"]})
        if not stack:
            raise ValidationFailure("missing_input", "El cálculo elegido no tiene variables.")

        water = np.zeros(spec.shape, dtype=bool)
        records, water_sources = None, {}
        for item in context["inputs"]:
            asset = item.get("asset")
            if not asset:
                raise ValidationFailure("missing_input", "Una capa de entrada no tiene su archivo registrado.")
            role = item["role"]
            inputs.append({"role": role, "version_id": item["version_id"], "sha256": asset["sha256"]})
            if role == "water_mask":
                found, rule, uncovered = water_from_raster(fetch(asset, "mascara_agua.tif"), spec)
                if uncovered > 0.001:
                    warnings.append(
                        issue(
                            "water_mask_coverage",
                            f"La máscara de agua no cubre el {100 * uncovered:.1f} % de la cuadrícula.",
                        )
                    )
                water |= found
                water_sources[role] = rule | {"cells": int((found & mask).sum())}
                continue
            frame = gpd.read_file(fetch(asset, f"{role}.gpkg"), engine="pyogrio").to_crs(spec.epsg)
            if role == "flood_inventory":
                records = list(frame.geometry.values)
            else:
                found = water_from_polygons(spec, frame.geometry.values)
                water |= found
                rule = "polígonos de agua de la capa de cauces"
                water_sources[role] = {"rule": rule, "cells": int((found & mask).sum())}
        if records is None:
            raise ValidationFailure("missing_input", "Falta el inventario de inundaciones.")

        complete = mask & np.all([np.isfinite(values) for values in stack.values()], axis=0)
        valid = complete & ~water
        result = train_susceptibility(spec, stack, valid, water & mask, records, options, log.info)
        summary = result["summary"]
        summary["water_cells"] = int((water & mask).sum())
        summary["water_sources"] = water_sources
        summary["variables"] = result["variables"]
        summary["target"], notes = acceptance(summary)
        warnings += notes

        if model["is_test_material"]:
            warnings.append(issue("test_material", "Entrenado con material de prueba: no usar como resultado."))
        if not water_sources:
            warnings.append(issue("water_not_excluded", "No se excluyó el agua: no se eligió ninguna fuente."))
        elif len(water_sources) < 2:
            warnings.append(issue("single_water_source", "El agua se excluyó con una sola fuente."))
        if summary["records"]["used"] < summary["records"]["records"]:
            warnings.append(
                issue(
                    "records_not_used",
                    f"{summary['records']['used']} de {summary['records']['records']} registros caen en celdas "
                    "válidas; el resto queda fuera del área o sobre agua y no se usa como ejemplo.",
                )
            )
        warnings.append(
            issue(
                "relative_probability",
                f"La probabilidad corresponde a una muestra con {options.negative_ratio} celda(s) no inundada(s) por "
                "cada inundada. Sirve para comparar zonas; no es la frecuencia real de inundación.",
            )
        )

        dataset = workdir / "conjunto_entrenamiento.csv"
        with dataset.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(result["dataset_header"])
            writer.writerows(result["dataset_rows"])
        bundle = workdir / "modelo_lightgbm.json"
        import lightgbm

        bundle.write_text(
            json.dumps(
                {
                    "model_id": model["id"],
                    "library": {"lightgbm": lightgbm.__version__},
                    "parameters": PARAMS,
                    "rounds": ROUNDS,
                    "variables": result["variables"],
                    "combination": "promedio de la probabilidad de cada modelo",
                    "models": result["models"],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assets = [
            {"kind": "dataset"} | store(dataset, "text/csv"),
            {"kind": "model"} | store(bundle, "application/json"),
        ]

        probability = result["probability"]
        stats = statistics(probability)
        raster = workdir / "probabilidad.tif"
        tags = {
            "GEOFLOOD_MODEL_ID": model["id"],
            "GEOFLOOD_GRID_ID": grid["id"],
            "GEOFLOOD_TARGET_MET": str(summary["target"]["met"]).lower(),
        } | ({TEST_TAG: "true"} if model["is_test_material"] else {})
        write_variable(spec, probability, raster, tags)
        preview = workdir / "probabilidad.png"
        # Escala fija de 0 a 1 para que los mapas de distintos modelos sean comparables.
        view = write_preview(spec, probability, stats | {"min": 0.0, "p98": 1.0, "max": 1.0}, preview)
        mapped = {"kind": "probability"} | store(raster, "image/tiff")
        mapped |= {
            "preview_path": store(preview, "image/png")["object_path"],
            "preview_bounds": view["bounds"],
            "scale": view["scale"],
            "stats": stats,
        }

        products = build_products(spec, stack, result, options.seed, workdir, store, tags)
        summary |= products["summary"]
        warnings += products["warnings"]
        assets.append(products["asset"])
        if products["polygons"]:
            assets.append(products["polygons"])

        variables = [{"code": code} | described[code] | report for code, report in result["variable_report"].items()]
        gateway.rpc(
            "complete_model",
            {
                "p_model": model["id"],
                "r": {
                    "variables": variables,
                    "metrics": result["metrics"],
                    "assets": assets,
                    "maps": [mapped, products["map"]],
                    "shap": products["shap"],
                    "summary": summary,
                    "warnings": warnings,
                    "processing_info": {
                        "software": {
                            "geoflood": __version__,
                            "numpy": np.__version__,
                            "lightgbm": lightgbm.__version__,
                            **native_versions(),
                        },
                        "grid": spec.as_record() | {"cells_inside": int(mask.sum())},
                        "folds": FOLDS,
                        "rounds": ROUNDS,
                        "lightgbm_parameters": PARAMS,
                        "inputs": inputs,
                        "seconds": round(time.perf_counter() - started, 1),
                    },
                },
            },
        )
    except Exception as exc:
        known = isinstance(exc, ValidationFailure)
        if known:
            code, message = exc.code, exc.errors[0]["message"]
        else:
            log.exception("Entrenamiento %s interrumpido", model["id"])
            code, message = "processing_error", "Error interno durante el entrenamiento. Vuelve a intentarlo."
        try:
            gateway.remove(bucket, uploaded)
        except Exception:
            log.exception("No se pudieron retirar archivos incompletos")
        gateway.rpc("fail_model", {"p_model": model["id"], "p_code": code, "p_message": message})
        return "invalid" if known else "failed"
    log.info("Entrenamiento %s terminado", model["id"])
    return "succeeded"
