"""Constantes del área de estudio y utilidades compartidas."""

import hashlib
from pathlib import Path

import numpy as np
import shapely
from pyproj import CRS, Transformer

# Cuadrícula común: WGS 84 / UTM 17 N (la ciudad de Esmeraldas está al norte del ecuador).
GRID_EPSG = 32617
GRID_RESOLUTION_M = 12.5

# Ventana amplia alrededor de la ciudad de Esmeraldas (lon mín, lat mín, lon máx, lat máx).
# Sirve para rechazar archivos de otro lugar o con un CRS mal declarado; no delimita el área urbana.
STUDY_WINDOW = (-79.85, 0.75, -79.45, 1.15)

# Material sintético: los archivos de prueba llevan esta marca y nunca se publican.
TEST_PROPERTY = "material_prueba"
TEST_TAG = "GEOFLOOD_MATERIAL_PRUEBA"


class ValidationFailure(Exception):
    """El archivo se rechaza. `errors` es una lista de {"code", "message"} en español."""

    def __init__(self, code: str, message: str, *more: dict):
        super().__init__(message)
        self.errors = [{"code": code, "message": message}, *more]

    @property
    def code(self) -> str:
        return self.errors[0]["code"]


def issue(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reproject_geometry(geometry, source, target):
    transformer = Transformer.from_crs(CRS.from_user_input(source), CRS.from_user_input(target), always_xy=True)
    return shapely.transform(geometry, lambda xy: np.column_stack(transformer.transform(xy[:, 0], xy[:, 1])))


def intersects_study_window(bounds) -> bool:
    west, south, east, north = bounds
    w, s, e, n = STUDY_WINDOW
    return not (east < w or west > e or north < s or south > n)


def crs_label(crs) -> str:
    """Etiqueta legible: «EPSG:32617» cuando se reconoce; si no, el nombre del CRS."""
    parsed = CRS.from_user_input(crs)
    authority = parsed.to_authority(min_confidence=70)
    return f"{authority[0]}:{authority[1]}" if authority else parsed.name


def require_identifiable_crs(crs) -> CRS:
    if crs is None:
        raise ValidationFailure(
            "crs_missing",
            "El archivo no declara un sistema de referencia de coordenadas. "
            "Expórtalo incluyendo su CRS (por ejemplo, EPSG:4326 o EPSG:32617).",
        )
    parsed = CRS.from_user_input(crs.to_wkt() if hasattr(crs, "to_wkt") else crs)
    name = parsed.name.lower()
    if not (parsed.is_geographic or parsed.is_projected) or "undefined" in name or "unknown" in name:
        raise ValidationFailure(
            "crs_unidentifiable", f"No se puede identificar el sistema de referencia declarado («{parsed.name}»)."
        )
    return parsed


# Causas de invalidez que informa GEOS, en español. Conservan las coordenadas entre corchetes.
GEOS_REASONS = {
    "Ring Self-intersection": "un anillo se cruza consigo mismo",
    "Self-intersection": "el contorno se cruza consigo mismo",
    "Too few points in geometry component": "una parte tiene muy pocos puntos",
    "Hole lies outside shell": "un hueco queda fuera del contorno",
    "Holes are nested": "hay huecos dentro de otros huecos",
    "Interior is disconnected": "el interior queda dividido",
    "Nested shells": "hay contornos dentro de otros",
    "Duplicate Rings": "hay anillos repetidos",
    "Invalid Coordinate": "hay una coordenada no válida",
    "Topology Validation Error": "error de topología",
}


def validity_in_spanish(reason: str) -> str:
    name, bracket, rest = reason.partition("[")
    text = GEOS_REASONS.get(name.strip(), name.strip())
    return f"{text} [{rest}" if bracket else text
