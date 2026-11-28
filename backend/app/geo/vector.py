"""RF-002 · Lectura y validación de capas vectoriales (perímetro, inventario, cauces y red vial)."""

import json
import math
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyogrio
import shapely
from shapely.validation import explain_validity

from .common import (
    GRID_EPSG,
    STUDY_WINDOW,
    TEST_PROPERTY,
    ValidationFailure,
    crs_label,
    intersects_study_window,
    issue,
    reproject_geometry,
    require_identifiable_crs,
    validity_in_spanish,
)

POLYGONS = {"Polygon", "MultiPolygon"}
LINES = {"LineString", "MultiLineString"}
POINTS = {"Point", "MultiPoint"}

ALLOWED_TYPES = {
    "perimeter": POLYGONS,
    "flood_inventory": POINTS | POLYGONS,
    "waterways": LINES | POLYGONS,
    "road_network": LINES,
}
TYPE_DESCRIPTIONS = {
    "perimeter": "polígonos",
    "flood_inventory": "puntos o polígonos",
    "waterways": "líneas o polígonos",
    "road_network": "líneas",
}

# Superficie razonable de un perímetro urbano, en km².
PERIMETER_AREA_KM2 = (0.5, 600.0)
MAX_UNZIPPED_BYTES = 500 * 1024 * 1024


@dataclass
class VectorLayer:
    """Capa validada: `wgs84` para PostGIS y `projected` (EPSG:32617) para el archivo derivado."""

    wgs84: gpd.GeoDataFrame
    projected: gpd.GeoDataFrame
    crs_original: str
    geometry_types: list
    is_test_material: bool
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def extent_wgs84(self) -> list:
        return [round(float(v), 8) for v in self.wgs84.total_bounds]


def _indices(mask) -> str:
    found = [int(i) for i in np.flatnonzero(mask)]
    shown = ", ".join(str(i + 1) for i in found[:10])
    return shown + (f" y {len(found) - 10} más" if len(found) > 10 else "")


def _extract_shapefile(path: Path, workdir: Path) -> Path:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValidationFailure("unreadable", "El archivo .zip está dañado o no es un ZIP.") from exc
    with archive:
        entries = [e for e in archive.infolist() if not e.is_dir() and "__MACOSX" not in e.filename]
        if sum(e.file_size for e in entries) > MAX_UNZIPPED_BYTES:
            raise ValidationFailure("file_too_large", "El contenido descomprimido del ZIP es demasiado grande.")
        shapefiles = [e for e in entries if e.filename.lower().endswith(".shp")]
        if len(shapefiles) != 1:
            raise ValidationFailure(
                "shapefile_count", f"El ZIP debe contener exactamente un Shapefile (.shp); contiene {len(shapefiles)}."
            )
        stem = shapefiles[0].filename[:-4].lower()
        parts = {e.filename[len(stem) :].lower(): e for e in entries if e.filename[:-4].lower() == stem}
        missing = [x for x in (".shx", ".dbf") if x not in parts]
        if missing:
            raise ValidationFailure("shapefile_incomplete", f"Faltan archivos del Shapefile: {', '.join(missing)}.")
        if ".prj" not in parts:
            raise ValidationFailure("crs_missing", "El Shapefile no incluye el archivo .prj que declara su CRS.")
        target = workdir / "shapefile"
        target.mkdir(exist_ok=True)
        # Se extraen solo los componentes conocidos y con nombres controlados.
        for extension in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
            if extension in parts:
                (target / f"capa{extension}").write_bytes(archive.read(parts[extension]))
        return target / "capa.shp"


def _check_geojson(path: Path) -> bool:
    """Confirma que sea GeoJSON real (evita que GDAL abra otros formatos) e indica si declara CRS."""
    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValidationFailure("unreadable", "El archivo no es un JSON válido en UTF-8.") from exc
    kinds = {"FeatureCollection", "Feature", "GeometryCollection", *POLYGONS, *LINES, *POINTS}
    if not isinstance(document, dict) or document.get("type") not in kinds:
        raise ValidationFailure("unreadable", "El archivo no es un GeoJSON.")
    return bool(document.get("crs"))


def read_vector(path: Path, workdir: Path) -> tuple[gpd.GeoDataFrame, bool]:
    """Devuelve la capa y si el CRS se asumió por la norma GeoJSON (RFC 7946)."""
    suffix = path.suffix.lower()
    assumed = False
    layer = None
    if suffix == ".zip":
        path = _extract_shapefile(path, workdir)
        driver = "ESRI Shapefile"
    elif suffix in (".geojson", ".json"):
        assumed = not _check_geojson(path)
        driver = "GeoJSON"
    elif suffix == ".gpkg":
        with path.open("rb") as handle:
            if not handle.read(16).startswith(b"SQLite format 3"):
                raise ValidationFailure("unreadable", "El archivo no es un GeoPackage.")
        driver = "GPKG"
    else:
        raise ValidationFailure("unsupported_format", "Usa GeoJSON, GeoPackage o un Shapefile comprimido en ZIP.")

    try:
        if driver == "GPKG":
            names = [str(name) for name, geometry in pyogrio.list_layers(path) if geometry is not None]
            if len(names) != 1:
                raise ValidationFailure(
                    "layer_count",
                    f"El GeoPackage debe tener una sola capa con geometrías; tiene {len(names)}"
                    + (f" ({', '.join(names[:8])})." if names else "."),
                )
            layer = names[0]
        found = pyogrio.read_info(path, layer=layer)["driver"]
        if found != driver:
            raise ValidationFailure("unreadable", f"El contenido no corresponde al formato {driver}.")
        frame = gpd.read_file(path, layer=layer, engine="pyogrio")
    except ValidationFailure:
        raise
    except Exception as exc:
        raise ValidationFailure("unreadable", "No se pudo leer la capa: el archivo está dañado o incompleto.") from exc

    if not isinstance(frame, gpd.GeoDataFrame):
        raise ValidationFailure("no_geometry", "El archivo no contiene geometrías.")
    return frame, assumed


def _json_value(value):
    if value is None:
        return None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, (datetime, date)):
        text = value.isoformat()
        return None if text == "NaT" else text
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_json_value(v) for v in list(value)[:100]]
    text = str(value)
    return None if text in ("NaT", "<NA>", "nan") else text.replace("\x00", "")[:2000]


def feature_records(layer: VectorLayer):
    """Entidades listas para `add_features` (GeoJSON en EPSG:4326)."""
    geometry_column = layer.wgs84.geometry.name
    columns = [c for c in layer.wgs84.columns if c != geometry_column][:100]
    for index, row in enumerate(layer.wgs84.itertuples(index=False, name=None)):
        values = dict(zip(layer.wgs84.columns, row, strict=True))
        yield {
            "index": index,
            "geometry": json.loads(shapely.to_geojson(values[geometry_column])),
            "properties": {str(c): _json_value(values[c]) for c in columns},
        }


def _is_marked_as_test(frame: gpd.GeoDataFrame) -> bool:
    for column in frame.columns:
        if str(column).lower() == TEST_PROPERTY:
            return any(str(v).strip().lower() in ("true", "1", "1.0", "si", "sí") for v in frame[column])
    return False


def validate_vector(path: Path, category: str, workdir: Path, max_features: int = 50_000) -> VectorLayer:
    frame, assumed_crs = read_vector(path, workdir)
    source_crs = require_identifiable_crs(frame.crs)
    warnings: list = []

    if len(frame) == 0:
        raise ValidationFailure("empty_layer", "La capa no contiene entidades.")
    if len(frame) > max_features:
        raise ValidationFailure(
            "too_many_features", f"La capa tiene {len(frame)} entidades; el máximo admitido es {max_features}."
        )

    geometries = np.asarray(frame.geometry.array, dtype=object)
    missing = shapely.is_missing(geometries) | shapely.is_empty(geometries)
    if missing.any():
        raise ValidationFailure("empty_geometry", f"Hay entidades sin geometría (posiciones {_indices(missing)}).")

    bounds = shapely.total_bounds(geometries)
    if not np.isfinite(bounds).all():
        raise ValidationFailure("invalid_coordinates", "Hay coordenadas no numéricas o infinitas.")
    if assumed_crs:
        if not (-180 <= bounds[0] and bounds[2] <= 180 and -90 <= bounds[1] and bounds[3] <= 90):
            raise ValidationFailure(
                "crs_unidentifiable",
                "Las coordenadas parecen proyectadas, pero el GeoJSON no declara su sistema de referencia.",
            )
        warnings.append(issue("crs_assumed", "GeoJSON sin CRS declarado: se interpreta como WGS 84 (RFC 7946)."))

    types = shapely.get_type_id(geometries)
    names = np.array([shapely.GeometryType(int(t)).name for t in types])
    canonical = {name.upper(): name for name in POLYGONS | LINES | POINTS}
    found_types = [canonical.get(n, "GeometryCollection" if n == "GEOMETRYCOLLECTION" else n.title()) for n in names]
    wrong = np.array([t not in ALLOWED_TYPES[category] for t in found_types])
    if wrong.any():
        kinds = ", ".join(sorted({t for t, bad in zip(found_types, wrong, strict=True) if bad}))
        raise ValidationFailure(
            "geometry_type",
            f"Esta capa admite {TYPE_DESCRIPTIONS[category]}; se encontró {kinds} (posiciones {_indices(wrong)}). "
            "Comprueba que elegiste el tipo de capa correcto al importar.",
        )

    geometries = shapely.force_2d(geometries)
    invalid = ~shapely.is_valid(geometries)
    if invalid.any():
        first = int(np.flatnonzero(invalid)[0])
        raise ValidationFailure(
            "invalid_geometry",
            f"Hay geometrías no válidas (posiciones {_indices(invalid)}). "
            f"Primera causa: {validity_in_spanish(explain_validity(geometries[first]))}. "
            "Corrígelas en tu SIG y vuelve a cargar.",
        )

    flat = gpd.GeoDataFrame(frame.drop(columns=frame.geometry.name), geometry=list(geometries), crs=source_crs)
    try:
        wgs84 = flat.to_crs(4326)
    except Exception as exc:
        raise ValidationFailure("reprojection_failed", "No se pudo reproyectar la capa a WGS 84.") from exc
    box = wgs84.total_bounds
    if not np.isfinite(box).all():
        raise ValidationFailure("reprojection_failed", "La reproyección produjo coordenadas no válidas.")

    if category == "perimeter":
        w, s, e, n = STUDY_WINDOW
        if not (box[0] >= w and box[1] >= s and box[2] <= e and box[3] <= n):
            raise ValidationFailure(
                "outside_area",
                "El perímetro queda fuera del entorno de la ciudad de Esmeraldas "
                f"(extensión leída: {', '.join(f'{v:.4f}' for v in box)}). Revisa el archivo y su CRS.",
            )
    elif not intersects_study_window(box):
        raise ValidationFailure(
            "outside_area", "La capa no toca el entorno de la ciudad de Esmeraldas. Revisa el archivo y su CRS."
        )

    marked = _is_marked_as_test(frame)
    info: dict = {
        "source_feature_count": int(len(frame)),
        "reprojection": f"{crs_label(source_crs)} → EPSG:{GRID_EPSG}",
    }

    projected = flat.to_crs(GRID_EPSG)
    if not shapely.is_valid(np.asarray(projected.geometry.array, dtype=object)).all():
        raise ValidationFailure("invalid_geometry", "Una geometría deja de ser válida al reproyectarla a UTM 17 N.")

    if category == "perimeter":
        union = shapely.union_all(np.asarray(projected.geometry.array, dtype=object))
        if union.geom_type not in POLYGONS or not union.is_valid or union.is_empty:
            raise ValidationFailure("invalid_geometry", "No se pudo componer un polígono válido con el perímetro.")
        area_km2 = union.area / 1e6
        low, high = PERIMETER_AREA_KM2
        if not low <= area_km2 <= high:
            raise ValidationFailure(
                "implausible_area",
                f"El perímetro mide {area_km2:,.3f} km²; se esperaba entre {low} y {high} km² para un área urbana.",
            )
        parts = len(getattr(union, "geoms", [union]))
        if len(frame) > 1:
            warnings.append(issue("dissolved", f"Se unieron {len(frame)} polígonos en un solo perímetro."))
        if parts > 1:
            warnings.append(
                issue("multipart", f"El perímetro tiene {parts} partes separadas. Confirma que sea correcto.")
            )
        attributes = {}
        if len(frame) == 1:
            attributes = {c: [frame.iloc[0][c]] for c in frame.columns if c != frame.geometry.name}
        projected = gpd.GeoDataFrame(attributes or {"partes": [parts]}, geometry=[union], crs=GRID_EPSG)
        wgs84 = gpd.GeoDataFrame(
            projected.drop(columns="geometry"),
            geometry=[reproject_geometry(union, GRID_EPSG, 4326)],
            crs=4326,
        )
        if not wgs84.geometry.is_valid.all():
            raise ValidationFailure("invalid_geometry", "El perímetro no es válido en WGS 84.")
        info["area_km2"] = round(area_km2, 4)
        info["parts"] = parts
    elif not wgs84.geometry.is_valid.all():
        raise ValidationFailure("invalid_geometry", "Una geometría deja de ser válida al reproyectarla a WGS 84.")

    return VectorLayer(
        wgs84=wgs84,
        projected=projected,
        crs_original=crs_label(source_crs),
        geometry_types=sorted(set(wgs84.geom_type)),
        is_test_material=marked,
        warnings=warnings,
        info=info,
    )


def write_geopackage(layer: VectorLayer, destination: Path, name: str) -> None:
    frame = layer.projected.rename(columns={c: f"{c}_origen" for c in layer.projected.columns if c.lower() == "fid"})
    frame.to_file(destination, layer=name, driver="GPKG", engine="pyogrio")
