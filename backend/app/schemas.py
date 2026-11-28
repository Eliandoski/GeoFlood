import re
import unicodedata
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

RASTER_CATEGORIES = ("elevation", "satellite", "precipitation", "water_mask")
EXTENSIONS = {"vector": (".geojson", ".json", ".gpkg", ".zip"), "raster": (".tif", ".tiff")}

Category = Literal[
    "perimeter",
    "flood_inventory",
    "waterways",
    "road_network",
    "elevation",
    "satellite",
    "precipitation",
    "water_mask",
]


def safe_filename(name: str) -> str:
    """Nombre apto para una ruta de Storage, conservando la extensión."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    ascii_name = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    stem, dot, extension = ascii_name.rpartition(".")
    if not dot:
        stem, extension = ascii_name, ""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_")[:80] or "archivo"
    extension = re.sub(r"[^A-Za-z0-9]", "", extension).lower()[:8]
    return f"{stem}.{extension}" if extension else stem


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: Category
    layer_name: str = Field(min_length=3, max_length=160)
    source_name: str = Field(min_length=2, max_length=200)
    source_organization: str = Field(default="", max_length=200)
    source_url: str = Field(default="", max_length=500)
    source_date: date
    license_terms: str = Field(default="", max_length=2000)
    notes: str = Field(default="", max_length=2000)
    is_test_material: bool = False
    value_type: Literal["continuous", "categorical"] | None = None
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)

    @field_validator("source_url")
    @classmethod
    def _url(cls, value: str) -> str:
        if value and not value.lower().startswith(("https://", "http://")):
            raise ValueError("La dirección de la fuente debe empezar con http:// o https://")
        return value

    @field_validator("source_date")
    @classmethod
    def _date(cls, value: date) -> date:
        if value > date.today() + timedelta(days=1):
            raise ValueError("La fecha de la fuente no puede estar en el futuro")
        return value

    @property
    def data_type(self) -> str:
        return "raster" if self.category in RASTER_CATEGORIES else "vector"

    @model_validator(mode="after")
    def _license(self):
        # RNF-OTR-004: los datos reales entran con sus condiciones de uso; después no se pueden editar.
        if not self.is_test_material and len(self.license_terms) < 3:
            raise ValueError("Indica las condiciones de uso de la fuente (obligatorio para datos reales)")
        return self

    @model_validator(mode="after")
    def _extension(self):
        allowed = EXTENSIONS[self.data_type]
        if not safe_filename(self.filename).endswith(allowed):
            raise ValueError(f"Formato no admitido para esta capa. Usa: {', '.join(allowed)}")
        if self.category == "water_mask":
            self.value_type = "categorical"  # son clases: nunca se interpolan
        elif self.data_type == "vector":
            self.value_type = None
        elif self.value_type is None:
            self.value_type = "continuous"
        return self


class ProcessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_path: str = Field(min_length=1, max_length=600)


class VariablesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    waterways_version_id: UUID | None = None
    road_network_version_id: UUID | None = None
    elevation_version_id: UUID | None = None
    satellite_version_id: UUID | None = None
    density_radius_m: int = Field(default=500, ge=100, le=2000)
    hydrology_resolution_m: float = Field(default=30, ge=12.5, le=90)

    @model_validator(mode="after")
    def _inputs(self):
        chosen = (
            self.waterways_version_id,
            self.road_network_version_id,
            self.elevation_version_id,
            self.satellite_version_id,
        )
        if not any(chosen):
            raise ValueError("Elige al menos una capa de entrada")
        return self


class ModelRequest(BaseModel):
    """Entrenamiento del módulo 3. Los valores por defecto se fijaron antes de evaluar ningún modelo."""

    model_config = ConfigDict(extra="forbid")

    variables_run_id: UUID
    flood_inventory_version_id: UUID
    waterways_version_id: UUID | None = None
    water_mask_version_id: UUID | None = None
    vif_threshold: float = Field(default=5, ge=2, le=50)
    block_size_m: int = Field(default=1000, ge=500, le=3000)
    buffer_m: int = Field(default=250, ge=0, le=1000)
    exclusion_m: int = Field(default=200, ge=50, le=1000)
    negative_ratio: int = Field(default=1, ge=1, le=5)
    repetitions: int = Field(default=10, ge=1, le=20)
    seed: int = Field(default=42, ge=0, le=1_000_000_000)


class ExplainRequest(BaseModel):
    """Punto que se quiere explicar, en grados (WGS 84)."""

    model_config = ConfigDict(extra="forbid")

    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)


Role = Literal["admin", "data_admin", "analyst", "risk_manager", "planner"]
MIN_PASSWORD = 10


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(min_length=MIN_PASSWORD, max_length=72)


class AccountCreate(PasswordReset):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=160)
    roles: list[Role] = Field(min_length=1, max_length=5)


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(max_length=160)
    roles: list[Role] = Field(max_length=5)
    is_active: bool


class IncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal["incident", "change"]
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=4000)
    severity: Literal["low", "medium", "high"] = "low"
    occurred_at: AwareDatetime | None = None


class ResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    resolution: str = Field(min_length=3, max_length=4000)
