"""Lanzamiento del procesamiento: Cloud Run Jobs en la nube o subproceso en desarrollo."""

import os
import subprocess
import sys
from pathlib import Path

from .config import Settings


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
    def start(self, job_id: str) -> str | None:
        process = subprocess.Popen(
            [sys.executable, "-m", "app.worker", "--job-id", job_id],
            cwd=Path(__file__).resolve().parent.parent,
            env=os.environ.copy(),
        )
        return f"local:{process.pid}"


def build_runner(settings: Settings):
    return LocalJobRunner() if settings.job_runner == "local" else CloudRunJobRunner(settings)
