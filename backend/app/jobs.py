"""Lanzamiento del procesamiento.

- `local`: el worker es un proceso del mismo servicio y los trabajos van en cola, de uno en uno.
  Es el modo de un único servidor pequeño (Render) y de desarrollo.
- `cloudrun`: cada trabajo es una ejecución de un Cloud Run Job.
"""

import logging
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from .config import Settings

log = logging.getLogger("geoflood.jobs")
BACKEND_DIR = Path(__file__).resolve().parent.parent


class CloudRunJobRunner:
    SCOPE = "https://www.googleapis.com/auth/cloud-platform"

    def __init__(self, settings: Settings, session=None):
        if not settings.gcp_project_id:
            raise RuntimeError("Falta GCP_PROJECT_ID para lanzar Cloud Run Jobs.")
        self.url = (
            f"https://run.googleapis.com/v2/projects/{settings.gcp_project_id}"
            f"/locations/{settings.gcp_region}/jobs/{settings.cloud_run_job_name}:run"
        )
        self._session = session

    def _authorized_session(self):
        if self._session is None:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession

            credentials, _ = google.auth.default(scopes=[self.SCOPE])
            self._session = AuthorizedSession(credentials)
        return self._session

    def start(self, job_id: str) -> str | None:
        body = {"overrides": {"containerOverrides": [{"env": [{"name": "JOB_ID", "value": job_id}]}]}}
        response = self._authorized_session().post(self.url, json=body, timeout=30)
        response.raise_for_status()
        metadata = response.json().get("metadata", {})
        return metadata.get("name") or response.json().get("name")


class LocalJobRunner:
    """Cola en memoria con un solo proceso activo, para no agotar la memoria del servidor.

    La base de datos es la fuente de verdad: `recover` vuelve a encolar tras un reinicio los
    trabajos que siguen pendientes, y `claim_job` impide que uno se procese dos veces.
    """

    def __init__(self, settings: Settings, gateway=None, command: list[str] | None = None):
        self.timeout = settings.job_timeout_seconds
        self.gateway = gateway
        self.command = command or [sys.executable, "-m", "app.worker", "--job-id"]
        self._queue: queue.Queue[str] = queue.Queue()
        self._waiting: set[str] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self, job_id: str) -> str | None:
        with self._lock:
            if job_id not in self._waiting:
                self._waiting.add(job_id)
                self._queue.put(job_id)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._consume, name="trabajos", daemon=True)
                self._thread.start()
        return f"local:{job_id}"

    def recover(self) -> int:
        count = 0
        for table in ("import_jobs", "analysis_runs", "models"):
            rows = self.gateway.select(table, {"select": "id", "status": "eq.queued", "order": "created_at.asc"})
            for row in rows:
                self.start(row["id"])
            count += len(rows)
        return count

    def wait(self) -> None:
        """Espera a que la cola quede vacía (pruebas)."""
        self._queue.join()

    def _consume(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                self._execute(job_id)
            except Exception:
                log.exception("No se pudo ejecutar el trabajo %s", job_id)
            finally:
                with self._lock:
                    self._waiting.discard(job_id)
                self._queue.task_done()

    def _execute(self, job_id: str) -> None:
        try:
            code = subprocess.run(
                [*self.command, job_id], cwd=BACKEND_DIR, env=os.environ.copy(), timeout=self.timeout, check=False
            ).returncode
        except subprocess.TimeoutExpired:
            self._interrupted(
                job_id, "timeout", "El procesamiento superó el tiempo máximo. Prueba con un archivo más pequeño."
            )
            return
        if code != 0:
            log.error("El proceso del trabajo %s terminó con código %s", job_id, code)
            self._interrupted(
                job_id,
                "worker_stopped",
                "El procesamiento se interrumpió, posiblemente por falta de memoria. "
                "Reintenta o recorta el archivo al área de estudio.",
            )

    def _interrupted(self, job_id: str, code: str, message: str) -> None:
        # Cada función actúa solo sobre su tipo de trabajo y no cambia nada si ya estaba cerrado.
        self.gateway.rpc(
            "fail_job",
            {
                "p_job": job_id,
                "p_outcome": "failed",
                "p_code": code,
                "p_message": message,
                "p_errors": [{"code": code, "message": message}],
            },
        )
        self.gateway.rpc("fail_run", {"p_run": job_id, "p_code": code, "p_message": message})
        self.gateway.rpc("fail_model", {"p_model": job_id, "p_code": code, "p_message": message})


def build_runner(settings: Settings, gateway=None):
    if settings.job_runner == "local":
        return LocalJobRunner(settings, gateway)
    return CloudRunJobRunner(settings)
