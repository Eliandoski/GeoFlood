"""Trabajo del módulo 2: calcula las variables de una ejecución y registra sus archivos."""

import logging
import time
from pathlib import Path

import geopandas as gpd
import numpy as np

from . import __version__
from .config import Settings
from .geo.common import TEST_TAG, ValidationFailure, issue, sha256_file
from .geo.grid import GridSpec, perimeter_from_geojson, perimeter_mask
from .geo.spectral import compute_indices
from .geo.terrain import compute_terrain
from .geo.variables import STRETCH_FROM_P2, compute_source, statistics, write_preview, write_variable
from .versions import native_versions

log = logging.getLogger("geoflood.features")


def run_features(context: dict, gateway, settings: Settings, workdir: Path) -> str:
    run, grid = context["run"], context["grid"]
    bucket = settings.storage_bucket
    uploaded: list[str] = []
    started = time.perf_counter()

    def upload(local: Path, content_type: str) -> str:
        path = f"runs/{run['id']}/{local.name}"
        gateway.upload(bucket, path, local, content_type)
        uploaded.append(path)
        return path

    try:
        spec = GridSpec.from_record(grid)
        mask = perimeter_mask(spec, perimeter_from_geojson(grid["perimeter"], spec.epsg))
        radius = float(run["parameters"].get("density_radius_m", 500))
        variables, warnings, inputs = [], [], []
        if grid["is_test_material"]:
            warnings.append(issue("test_grid", "Calculado sobre un perímetro de prueba: no usar para resultados."))

        for item in context["inputs"]:
            asset = item.get("asset")
            if not asset:
                raise ValidationFailure("missing_input", "Una capa de entrada no tiene su archivo registrado.")
            role = item["role"]
            raster_input = role in ("elevation", "satellite")
            source = workdir / f"{role}.{'tif' if raster_input else 'gpkg'}"
            gateway.download(asset["bucket"], asset["object_path"], source, settings.max_upload_bytes * 4)
            if sha256_file(source) != asset["sha256"]:
                raise ValidationFailure("integrity", "Un archivo de entrada no coincide con el registrado (SHA-256).")
            if role == "elevation":
                resolution = float(run["parameters"].get("hydrology_resolution_m", 30))
                computed, notes = compute_terrain(source, spec, mask, resolution, settings.max_hydrology_cells)
            elif role == "satellite":
                computed, notes = compute_indices(source, spec, mask, workdir)
            else:
                frame = gpd.read_file(source, engine="pyogrio").to_crs(spec.epsg)
                computed, notes = compute_source(spec, mask, role, frame.geometry.values, radius)
                del frame
            warnings += notes
            inputs.append({"role": role, "version_id": item["version_id"], "sha256": asset["sha256"]})

            for code, name, unit, values, parameters in computed:
                stats = statistics(values)
                raster = workdir / f"{code}.tif"
                tags = {
                    "GEOFLOOD_RUN_ID": run["id"],
                    "GEOFLOOD_GRID_ID": grid["id"],
                    "GEOFLOOD_VARIABLE": code,
                    "GEOFLOOD_UNIT": unit,
                    "GEOFLOOD_SOURCE_SHA256": asset["sha256"],
                } | ({TEST_TAG: "true"} if run["is_test_material"] else {})
                write_variable(spec, values, raster, tags)
                preview = workdir / f"{code}.png"
                view = write_preview(spec, values, stats, preview, from_p2=code in STRETCH_FROM_P2)
                variables.append(
                    {
                        "code": code,
                        "name": name,
                        "unit": unit,
                        "bucket": bucket,
                        "object_path": upload(raster, "image/tiff"),
                        "size_bytes": raster.stat().st_size,
                        "sha256": sha256_file(raster),
                        "preview_path": upload(preview, "image/png"),
                        "preview_bounds": view["bounds"],
                        "scale": view["scale"],
                        "stats": stats,
                        "parameters": parameters | {"source_role": role},
                    }
                )

        gateway.rpc(
            "complete_run",
            {
                "p_run": run["id"],
                "r": {
                    "variables": variables,
                    "warnings": warnings,
                    "processing_info": {
                        "software": {"geoflood": __version__, "numpy": np.__version__, **native_versions()},
                        "grid": spec.as_record() | {"cells_inside": int(mask.sum())},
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
            log.exception("Cálculo %s interrumpido", run["id"])
            code, message = "processing_error", "Error interno durante el cálculo. Vuelve a intentarlo."
        try:
            gateway.remove(bucket, uploaded)
        except Exception:
            log.exception("No se pudieron retirar archivos incompletos")
        gateway.rpc("fail_run", {"p_run": run["id"], "p_code": code, "p_message": message})
        return "invalid" if known else "failed"
    log.info("Cálculo %s terminado", run["id"])
    return "succeeded"
