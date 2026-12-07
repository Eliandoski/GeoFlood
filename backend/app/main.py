"""API de GeoFlood-AI. Toda operación que modifica datos exige sesión y permiso."""

import logging
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from . import __version__
from .accounts import router as accounts_router
from .auth import Principal, TokenVerifier, get_principal, require
from .config import Settings, get_settings
from .errors import ApiError, validation_message
from .experiments import experiments, to_csv
from .explanations import ModelFiles
from .jobs import build_runner
from .ogc import router as ogc_router
from .schemas import (
    ExplainRequest,
    ImportRequest,
    ModelRequest,
    ProcessRequest,
    VariablesRequest,
    safe_filename,
)
from .supabase import SupabaseGateway
from .versions import native_versions

log = logging.getLogger("geoflood.api")


def create_app(settings: Settings | None = None, gateway=None, verifier=None, runner=None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        recover = getattr(app.state.runner, "recover", None)
        if recover:
            try:
                if count := recover():
                    log.info("%s trabajos pendientes vuelven a la cola", count)
            except Exception:
                log.exception("No se pudieron recuperar los trabajos pendientes")
        yield
        if hasattr(app.state.gateway, "close"):
            app.state.gateway.close()

    app = FastAPI(title="GeoFlood-AI API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.gateway = gateway or SupabaseGateway(settings)
    app.state.verifier = verifier or TokenVerifier(settings.base_url)
    app.state.runner = runner or build_runner(settings, app.state.gateway)
    app.state.model_files = ModelFiles(app.state.gateway)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError):
        details = []
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"] if part != "body")
            text = validation_message(error)
            details.append(f"{field}: {text}" if field else text)
        return JSONResponse({"error": {"code": "invalid_request", "message": "; ".join(details)}}, status_code=422)

    def launch(job_id: str, on_failure) -> str | None:
        """Lanza el procesamiento; si no arranca, lo deja registrado como fallido."""
        try:
            return app.state.runner.start(job_id)
        except Exception as exc:
            log.exception("No se pudo lanzar el trabajo %s", job_id)
            message = "No se pudo iniciar el procesamiento. Inténtalo de nuevo."
            on_failure(message)
            raise ApiError(502, "trigger_failed", message) from exc

    def start_job(version_id: str, kind: str, principal: Principal) -> dict:
        gw = app.state.gateway
        job_id = gw.rpc(
            "request_job",
            {
                "p_actor": principal.user_id,
                "p_version": version_id,
                "p_kind": kind,
                "p_stale_minutes": settings.job_stale_minutes,
            },
        )

        def record(message: str) -> None:
            gw.rpc(
                "fail_job",
                {
                    "p_job": job_id,
                    "p_outcome": "failed",
                    "p_code": "trigger_failed",
                    "p_message": message,
                    "p_errors": [{"code": "trigger_failed", "message": message}],
                },
            )

        execution = launch(job_id, record)
        if execution:
            gw.rpc("set_job_execution", {"p_job": job_id, "p_ref": execution})
        return {"job_id": job_id, "version_id": version_id, "status": "queued"}

    def version_record(version_id: str) -> dict:
        rows = app.state.gateway.select("layer_versions", {"id": f"eq.{version_id}", "select": "*"})
        if not rows:
            raise ApiError(404, "not_found", "La versión no existe.")
        return rows[0]

    app.include_router(accounts_router)
    app.include_router(ogc_router)

    @app.get("/health")
    def health():
        # Liviano a propósito: lo consultan las comprobaciones del alojamiento.
        return {"status": "ok", "version": __version__}

    @app.get("/health/native")
    def native():
        return native_versions()

    @app.get("/v1/me")
    def me(principal: Principal = Depends(get_principal)):
        return {
            "user_id": principal.user_id,
            "full_name": principal.full_name,
            "roles": list(principal.roles),
            "permissions": sorted(principal.permissions),
        }

    @app.post("/v1/imports", status_code=201)
    def create_import(body: ImportRequest, principal: Principal = Depends(require("layers.import"))):
        if body.size_bytes > settings.max_upload_bytes:
            limit = settings.max_upload_bytes // (1024 * 1024)
            raise ApiError(413, "file_too_large", f"El archivo supera el límite de {limit} MB.")
        payload = body.model_dump(mode="json") | {"filename": safe_filename(body.filename)}
        created = app.state.gateway.rpc("create_upload", {"p_actor": principal.user_id, "p": payload})
        return created | {"bucket": settings.storage_bucket}

    @app.post("/v1/imports/{version_id}/process", status_code=202)
    def process_import(
        version_id: UUID, body: ProcessRequest, principal: Principal = Depends(require("layers.process"))
    ):
        version = version_record(str(version_id))
        if body.object_path != version["upload_path"]:
            raise ApiError(400, "path_mismatch", "La referencia no corresponde al archivo registrado.")
        info = app.state.gateway.object_info(settings.storage_bucket, body.object_path)
        if info is None:
            raise ApiError(409, "file_missing", "El archivo todavía no está en Storage. Súbelo antes de procesar.")
        if int(info.get("size") or 0) > settings.max_upload_bytes:
            raise ApiError(413, "file_too_large", "El archivo subido supera el tamaño permitido.")
        return start_job(str(version_id), "ingest", principal)

    @app.post("/v1/layer-versions/{version_id}/normalize", status_code=202)
    def normalize(version_id: UUID, principal: Principal = Depends(require("layers.process"))):
        return start_job(str(version_id), "normalize", principal)

    @app.post("/v1/layer-versions/{version_id}/publish")
    def publish(version_id: UUID, principal: Principal = Depends(require("layers.publish"))):
        app.state.gateway.rpc("publish_layer_version", {"p_actor": principal.user_id, "p_version": str(version_id)})
        return {"version_id": str(version_id), "published": True}

    @app.post("/v1/layer-versions/{version_id}/unpublish")
    def unpublish(version_id: UUID, principal: Principal = Depends(require("layers.publish"))):
        app.state.gateway.rpc("unpublish_layer_version", {"p_actor": principal.user_id, "p_version": str(version_id)})
        return {"version_id": str(version_id), "published": False}

    @app.post("/v1/variables", status_code=202)
    def compute_variables(body: VariablesRequest, principal: Principal = Depends(require("layers.process"))):
        gw = app.state.gateway
        run_id = gw.rpc(
            "request_variables",
            {
                "p_actor": principal.user_id,
                "p": body.model_dump(mode="json", exclude_none=True),
                "p_stale_minutes": settings.job_stale_minutes,
            },
        )

        def record(message: str) -> None:
            gw.rpc("fail_run", {"p_run": run_id, "p_code": "trigger_failed", "p_message": message})

        launch(run_id, record)
        return {"run_id": run_id, "status": "queued"}

    @app.post("/v1/models", status_code=202)
    def train_model(body: ModelRequest, principal: Principal = Depends(require("layers.process"))):
        gw = app.state.gateway
        model_id = gw.rpc(
            "request_model",
            {
                "p_actor": principal.user_id,
                "p": body.model_dump(mode="json", exclude_none=True),
                "p_stale_minutes": settings.job_stale_minutes,
            },
        )

        def record(message: str) -> None:
            gw.rpc("fail_model", {"p_model": model_id, "p_code": "trigger_failed", "p_message": message})

        launch(model_id, record)
        return {"model_id": model_id, "status": "queued"}

    @app.get("/v1/experiments")
    def experiment_registry(format: str = "json", _: Principal = Depends(require("layers.read"))):
        if format not in ("json", "csv"):
            raise ApiError(422, "invalid_request", "format: usa json o csv.")
        rows = experiments(app.state.gateway)
        if format == "csv":
            return Response(
                to_csv(rows),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="experimentos-geoflood.csv"'},
            )
        return {"count": len(rows), "experiments": rows}

    @app.post("/v1/models/{model_id}/explain")
    def explain_cell(model_id: UUID, body: ExplainRequest, _: Principal = Depends(require("layers.read"))):
        return app.state.model_files.explain(str(model_id), body.longitude, body.latitude)

    @app.get("/v1/models/{model_id}/geojson")
    def export_classes(model_id: UUID, _: Principal = Depends(require("layers.read"))):
        return app.state.model_files.classes_geojson(str(model_id))

    @app.post("/v1/models/{model_id}/publish")
    def publish_model(model_id: UUID, principal: Principal = Depends(require("layers.publish"))):
        app.state.gateway.rpc("publish_model", {"p_actor": principal.user_id, "p_model": str(model_id)})
        return {"model_id": str(model_id), "published": True}

    @app.post("/v1/models/{model_id}/unpublish")
    def unpublish_model(model_id: UUID, principal: Principal = Depends(require("layers.publish"))):
        app.state.gateway.rpc("unpublish_model", {"p_actor": principal.user_id, "p_model": str(model_id)})
        return {"model_id": str(model_id), "published": False}

    return app


def __getattr__(name: str):
    # `uvicorn app.main:app` crea la aplicación al pedirla; importar el módulo no exige credenciales.
    if name == "app":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
