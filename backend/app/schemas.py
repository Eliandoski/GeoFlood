import re
import unicodedata
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RASTER_CATEGORIES = ("elevation", "satellite", "precipitation")
EXTENSIONS = {"vector": (".geojson", ".json", ".gpkg", ".zip"), "raster": (".tif", ".tiff")}

Category = Literal[
    "perimeter", "flood_inventory", "waterways", "road_network", "elevation", "satellite", "precipitation"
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
    def _extension(self):
        allowed = EXTENSIONS[self.data_type]
        if not safe_filename(self.filename).endswith(allowed):
            raise ValueError(f"Formato no admitido para esta capa. Usa: {', '.join(allowed)}")
        if self.data_type == "vector":
            self.value_type = None
        elif self.value_type is None:
            self.value_type = "continuous"
        return self


class ProcessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_path: str = Field(min_length=1, max_length=600)
