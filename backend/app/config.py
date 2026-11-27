"""Configuración leída del entorno. Las credenciales privadas solo existen en el backend."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str
    supabase_secret_key: SecretStr
    storage_bucket: str = "geodata"

    # Orígenes web autorizados (separados por comas).
    allowed_origins: str = "http://localhost:5173"

    # "cloudrun" lanza un Cloud Run Job; "local" ejecuta el worker en cola dentro del servicio.
    job_runner: Literal["cloudrun", "local"] = "cloudrun"
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"
    cloud_run_job_name: str = "geoflood-worker"
    job_stale_minutes: int = 30
    # Duración máxima de un trabajo en modo «local» (en Cloud Run la fija el propio Job).
    job_timeout_seconds: int = 900

    # Límites de entrada
    max_upload_bytes: int = 50 * 1024 * 1024
    max_features: int = 50_000
    max_raster_samples: int = 250_000_000
    max_grid_cells: int = 25_000_000
    # Celdas de la ventana de análisis hidrológico (módulo 2)
    max_hydrology_cells: int = 2_500_000

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def base_url(self) -> str:
        return self.supabase_url.rstrip("/")

    @model_validator(mode="after")
    def _check(self):
        if "*" in self.origins:
            raise ValueError("ALLOWED_ORIGINS no admite '*': indica las URL exactas del visor.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
