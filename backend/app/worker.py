"""Trabajo de procesamiento (Cloud Run Job): `JOB_ID=<uuid> python -m app.worker`."""

import argparse
import json
import logging
import os
import sys
import tempfile
import uuid
from pathlib import Path

from . import __version__
from .config import Settings, get_settings
from .errors import ApiError
from .features import run_features
from .geo.common import GRID_EPSG, TEST_TAG, ValidationFailure, issue, sha256_file
from .geo.grid import GridSpec, grid_for, perimeter_from_geojson, perimeter_mask, write_mask
from .geo.raster import inspect_raster, normalize_raster
from .geo.vector import feature_records, validate_vector, write_geopackage
from .supabase import SupabaseGateway
from .training import run_training
from .versions import native_versions

log = logging.getLogger("geoflood.worker")

CONTENT_TYPES = {
    ".geojson": "application/geo+json",
    ".json": "application/geo+json",
    ".gpkg": "application/geopackage+sqlite3",
    ".zip": "application/zip",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}
BATCH_FEATURES = 500
BATCH_BYTES = 4 * 1024 * 1024


def _software() -> dict:
    return {"geoflood": __version__, **native_versions()}


class JobRun:
    def __init__(self, context: dict, gateway, settings: Settings, workdir: Path):
        self.job = context["job"]
        self.version = context["version"]
        self.layer = context["layer"]
        self.registered_original = context.get("original")
        self.gateway = gateway
        self.settings = settings
        self.workdir = workdir
        self.bucket = settings.storage_bucket
        self.original: dict | None = None
        self.uploaded: list[str] = []

    def download_original(self) -> Path:
        path = self.version["upload_path"]
        destination = self.workdir / Path(path).name
        try:
            self.gateway.download(self.bucket, path, destination, self.settings.max_upload_bytes)
        except ApiError as exc:
            if exc.code != "file_too_large":
                raise
            limit = self.settings.max_upload_bytes // (1024 * 1024)
            raise ValidationFailure("file_too_large", f"El archivo supera el límite de {limit} MB.") from exc
        self.original = {
            "kind": "original",
            "bucket": self.bucket,
            "object_path": path,
            "size_bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
            "content_type": CONTENT_TYPES.get(destination.suffix.lower(), "application/octet-stream"),
        }
        return destination

    def store(self, local: Path, kind: str, name: str, processing: dict) -> dict:
        """Sube un derivado y devuelve el registro que lo vincula con la versión."""
        object_path = f"processed/{self.version['id']}/{self.job['id']}/{name}"
        content_type = CONTENT_TYPES.get(local.suffix.lower(), "application/octet-stream")
        self.gateway.upload(self.bucket, object_path, local, content_type)
        self.uploaded.append(object_path)
        return {
            "kind": kind,
            "bucket": self.bucket,
            "object_path": object_path,
            "size_bytes": local.stat().st_size,
            "sha256": sha256_file(local),
            "content_type": content_type,
            "processing": processing | {"software": _software(), "source_sha256": self.original["sha256"]},
        }

    # -- Vectores -------------------------------------------------------------
    def send_features(self, records) -> int:
        batch, size, total = [], 0, 0
        for record in records:
            batch.append(record)
            size += len(json.dumps(record))
            if len(batch) >= BATCH_FEATURES or size >= BATCH_BYTES:
                total += self.gateway.rpc("add_features", {"p_job": self.job["id"], "p_features": batch})
                batch, size = [], 0
        if batch:
            total += self.gateway.rpc("add_features", {"p_job": self.job["id"], "p_features": batch})
        return total

    def ingest_vector(self, source: Path) -> dict:
        category = self.layer["category"]
        layer = validate_vector(source, category, self.workdir, self.settings.max_features)
        warnings = list(layer.warnings)
        is_test = bool(self.version["is_test_material"] or layer.is_test_material)
        if layer.is_test_material and not self.version["is_test_material"]:
            warnings.append(issue("marked_as_test", "El archivo declara ser material de prueba: no podrá publicarse."))

        spec = None
        if category == "perimeter":
            # Se calcula antes de escribir nada: un perímetro sin cuadrícula posible se rechaza.
            union = layer.projected.geometry.iloc[0]
            spec = grid_for(union, max_cells=self.settings.max_grid_cells)

        count = self.send_features(feature_records(layer))
        processing = {"operation": "reprojection", "target_crs": f"EPSG:{GRID_EPSG}"}
        package = self.workdir / f"{category}_epsg{GRID_EPSG}.gpkg"
        write_geopackage(layer, package, category)
        assets = [self.store(package, "processed_vector", package.name, processing)]

        result = {
            "crs_original": layer.crs_original,
            "crs_processed": f"EPSG:{GRID_EPSG}",
            "extent_wgs84": layer.extent_wgs84,
            "feature_count": count,
            "geometry_types": layer.geometry_types,
            "is_test_material": is_test,
            "coverage_pct": None,
            "normalization_status": "done",
        }
        info = dict(layer.info) | {"software": _software()}

        if spec is not None:
            mask = perimeter_mask(spec, layer.projected.geometry.iloc[0])
            grid_id = str(uuid.uuid4())
            mask_file = self.workdir / "cuadricula_12_5m.tif"
            tags = {"GEOFLOOD_GRID_ID": grid_id} | ({TEST_TAG: "true"} if is_test else {})
            write_mask(spec, mask, mask_file, tags)
            assets.append(
                self.store(mask_file, "grid_mask", mask_file.name, {"operation": "grid_mask", "all_touched": True})
            )
            cells = int(mask.sum())
            result["grid"] = spec.as_record() | {"id": grid_id, "cells_inside": cells}
            result["coverage_pct"] = 100
            info["grid"] = {"cells_inside": cells, "width": spec.width, "height": spec.height}
        else:
            reference = self.gateway.rpc("reference_grid")
            if reference:
                grid_spec = GridSpec.from_record(reference)
                perimeter = perimeter_from_geojson(reference["perimeter"], grid_spec.epsg)
                touching = int(layer.projected.geometry.intersects(perimeter).sum())
                info["reference_perimeter"] = {
                    "grid_id": reference["id"],
                    "features_intersecting": touching,
                    "is_test_material": reference["is_test_material"],
                }
                result["grid_id"] = reference["id"]
                if touching < count:
                    warnings.append(
                        issue(
                            "outside_perimeter",
                            f"{count - touching} de {count} entidades no tocan el perímetro de referencia.",
                        )
                    )
            else:
                warnings.append(
                    issue("no_perimeter", "Aún no hay perímetro válido: no se comprobó la cobertura de la capa.")
                )

        return result | {"assets": assets, "warnings": warnings, "processing_info": info}

    # -- Rásteres -------------------------------------------------------------
    def normalize_onto(self, source: Path, reference: dict, is_test: bool) -> dict:
        spec = GridSpec.from_record(reference)
        perimeter = perimeter_from_geojson(reference["perimeter"], spec.epsg)
        mask = perimeter_mask(spec, perimeter)
        output = self.workdir / f"normalizado_epsg{spec.epsg}_12_5m.tif"
        derived_test = is_test or bool(reference["is_test_material"])
        tags = {"GEOFLOOD_GRID_ID": reference["id"], "GEOFLOOD_SOURCE_SHA256": self.original["sha256"]}
        if derived_test:
            tags[TEST_TAG] = "true"
        report = normalize_raster(source, output, spec, mask, self.version.get("value_type") or "continuous", tags)
        processing = report["processing"] | {"grid_is_test_material": bool(reference["is_test_material"])}
        asset = self.store(output, "normalized_raster", output.name, processing)
        warnings = []
        if reference["is_test_material"]:
            warnings.append(
                issue("test_grid", "Normalizado sobre un perímetro de prueba: repite la normalización con el oficial.")
            )
        if report["coverage_pct"] < 100:
            warnings.append(
                issue(
                    "partial_coverage",
                    f"Hay datos en el {report['coverage_pct']} % de las celdas del perímetro; el resto es NoData.",
                )
            )
        return {"asset": asset, "coverage_pct": report["coverage_pct"], "processing": processing, "warnings": warnings}

    def ingest_raster(self, source: Path) -> dict:
        inspection = inspect_raster(source, self.settings.max_raster_samples)
        is_test = bool(self.version["is_test_material"] or inspection["is_test_material"])
        warnings = list(inspection["warnings"])
        result = {
            "crs_original": inspection["crs_original"],
            "extent_wgs84": inspection["extent_wgs84"],
            "raster_metadata": inspection["metadata"],
            "is_test_material": is_test,
            "assets": [],
            "processing_info": {"software": _software()},
            "normalization_status": "pending_grid",
        }
        reference = self.gateway.rpc("reference_grid")
        if not reference:
            warnings.append(
                issue("no_perimeter", "Aún no hay perímetro válido: importa el perímetro y luego normaliza esta capa.")
            )
            return result | {"warnings": warnings}
        try:
            normalized = self.normalize_onto(source, reference, is_test)
        except ValidationFailure as failure:
            # El original es válido; solo no pudo alinearse con la cuadrícula vigente.
            return result | {
                "normalization_status": "failed",
                "normalization_error": failure.errors[0]["message"],
                "warnings": warnings,
            }
        result.update(
            normalization_status="done",
            grid_id=reference["id"],
            crs_processed=f"EPSG:{reference['epsg']}",
            coverage_pct=normalized["coverage_pct"],
            assets=[normalized["asset"]],
        )
        result["processing_info"]["normalization"] = normalized["processing"]
        return result | {"warnings": warnings + normalized["warnings"]}

    def run_normalize(self) -> None:
        source = self.download_original()
        expected = (self.registered_original or {}).get("sha256")
        if expected and expected != self.original["sha256"]:
            raise ValidationFailure("integrity", "El original en Storage no coincide con el registrado (SHA-256).")
        reference = self.gateway.rpc("reference_grid")
        if not reference:
            raise ValidationFailure("no_perimeter", "No hay un perímetro válido para definir la cuadrícula.")
        is_test = bool(self.version["is_test_material"])
        normalized = self.normalize_onto(source, reference, is_test)
        previous = [
            w
            for w in self.version.get("validation_warnings") or []
            if w.get("code") not in ("test_grid", "partial_coverage", "no_perimeter")
        ]
        self.gateway.rpc(
            "complete_normalize",
            {
                "p_job": self.job["id"],
                "r": {
                    "grid_id": reference["id"],
                    "crs_processed": f"EPSG:{reference['epsg']}",
                    "coverage_pct": normalized["coverage_pct"],
                    "processing_info": {"normalization": normalized["processing"]},
                    "warnings": previous + normalized["warnings"],
                    "assets": [normalized["asset"]],
                },
            },
        )

    def run_ingest(self) -> None:
        source = self.download_original()
        handler = self.ingest_vector if self.version["data_type"] == "vector" else self.ingest_raster
        result = handler(source)
        result["original"] = self.original
        self.gateway.rpc("complete_ingest", {"p_job": self.job["id"], "r": result})

    def fail(self, outcome: str, errors: list) -> None:
        try:
            self.gateway.remove(self.bucket, self.uploaded)
        except Exception:
            log.exception("No se pudieron retirar derivados incompletos")
        self.gateway.rpc(
            "fail_job",
            {
                "p_job": self.job["id"],
                "p_outcome": outcome,
                "p_code": errors[0]["code"],
                "p_message": errors[0]["message"],
                "p_errors": errors,
                "p_original": self.original,
            },
        )


def run_job(job_id: str, gateway, settings: Settings) -> str:
    """Devuelve «succeeded», «invalid», «failed» o «skipped»."""
    context = gateway.rpc("claim_job", {"p_job": job_id})
    if not context:
        # El identificador puede ser de un cálculo de variables (módulo 2).
        analysis = gateway.rpc("claim_run", {"p_run": job_id})
        if analysis:
            with tempfile.TemporaryDirectory(prefix="geoflood-") as directory:
                return run_features(analysis, gateway, settings, Path(directory))
        # …o de un entrenamiento (módulo 3).
        model = gateway.rpc("claim_model", {"p_model": job_id})
        if model:
            with tempfile.TemporaryDirectory(prefix="geoflood-") as directory:
                return run_training(model, gateway, settings, Path(directory))
        log.warning("El trabajo %s no está pendiente; no se hace nada.", job_id)
        return "skipped"
    with tempfile.TemporaryDirectory(prefix="geoflood-") as directory:
        run = JobRun(context, gateway, settings, Path(directory))
        try:
            if run.job["kind"] == "ingest":
                run.run_ingest()
            else:
                run.run_normalize()
        except ValidationFailure as failure:
            log.info("Trabajo %s rechazado: %s", job_id, failure.code)
            run.fail("invalid", failure.errors)
            return "invalid"
        except Exception:
            log.exception("Trabajo %s interrumpido", job_id)
            message = "Error interno durante el procesamiento. Vuelve a intentarlo; si persiste, revisa los registros."
            run.fail("failed", [issue("processing_error", message)])
            return "failed"
    log.info("Trabajo %s terminado", job_id)
    return "succeeded"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Procesa un trabajo de importación o normalización.")
    parser.add_argument("--job-id", default=os.environ.get("JOB_ID"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not args.job_id:
        parser.error("Indica --job-id o la variable JOB_ID.")
    settings = get_settings()
    gateway = SupabaseGateway(settings)
    try:
        # Un archivo rechazado es un resultado normal del trabajo: solo los fallos internos devuelven error.
        return 1 if run_job(str(uuid.UUID(args.job_id)), gateway, settings) == "failed" else 0
    finally:
        gateway.close()


if __name__ == "__main__":
    sys.exit(main())
