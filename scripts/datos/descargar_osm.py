"""Descarga vías y cauces de OpenStreetMap (Overpass) y los deja listos para importar.

Uso: descargar_osm.py <carpeta_respuestas_crudas> <carpeta_salida> <perímetro.geojson> [vias|cauces]
Solo envía al servicio el rectángulo de coordenadas de la zona.
Si la carpeta de respuestas crudas ya tiene `<nombre>.json`, la procesa sin volver a descargar.
"""

import json
import sys
from datetime import date
from pathlib import Path

import shapely
from shapely.geometry import LineString, shape
from shapely.ops import polygonize, unary_union

RAW, OUT, PERIMETER = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
MARGIN_DEG = 0.018  # unos 2 km alrededor del rectángulo de la zona
SERVER = "https://overpass-api.de/api/interpreter"
# Vías transitables por vehículos; se omiten senderos, escaleras, ciclovías y obras o proyectos.
ROADS = (
    "motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|"
    "unclassified|residential|living_street|service|road|track"
)

west, south, east, north = shapely.union_all(
    [shape(f["geometry"]) for f in json.loads(PERIMETER.read_text(encoding="utf-8"))["features"]]
).bounds
box = f"{south - MARGIN_DEG:.5f},{west - MARGIN_DEG:.5f},{north + MARGIN_DEG:.5f},{east + MARGIN_DEG:.5f}"

QUERIES = {
    "vias": f'[out:json][timeout:180];way["highway"~"^({ROADS})$"]({box});out tags geom;',
    "cauces": (
        f"[out:json][timeout:180];("
        f'way["waterway"~"^(river|stream|canal|drain|ditch|tidal_channel|riverbank)$"]({box});'
        f'way["natural"="water"]["water"~"^(river|stream|canal|lagoon|oxbow)$"]({box});'
        f'relation["natural"="water"]["water"~"^(river|stream|canal|lagoon|oxbow)$"]({box});'
        f'relation["waterway"="riverbank"]({box});'
        f");out body geom;"
    ),
}


def fetch(name: str, query: str) -> dict:
    import time

    saved = RAW / f"{name}.json"
    if saved.exists():
        document = json.loads(saved.read_bytes())
        stamp = document["osm3s"]["timestamp_osm_base"]
        print(f"{name}: respuesta ya descargada, {len(document['elements'])} elementos; datos al {stamp}")
        return document

    import httpx

    last = None
    for attempt in range(6):
        try:
            response = httpx.post(SERVER, data={"data": query}, timeout=300,
                                  headers={"User-Agent": "geoflood-data-fetch/1.0", "Accept": "application/json"})
            response.raise_for_status()
            document = response.json()
            if document.get("remark"):
                raise RuntimeError(document["remark"][:200])
            (RAW / f"{name}.json").write_bytes(response.content)
            print(f"{name}: {len(document['elements'])} elementos; datos al {document['osm3s']['timestamp_osm_base']}", flush=True)
            return document
        except Exception as error:
            last = error
            status = getattr(getattr(error, "response", None), "status_code", "")
            print(f"{name}: intento {attempt + 1} falló: {type(error).__name__} {status}", flush=True)
            time.sleep(20 * (attempt + 1))
    raise SystemExit(f"No se pudo descargar {name}: {last}")

def line(points) -> LineString | None:
    coords = [(round(p["lon"], 7), round(p["lat"], 7)) for p in points if p]
    if len(coords) < 2:
        return None
    geometry = LineString(coords)
    return geometry if geometry.length > 0 else None


def areas(element) -> list:
    """Polígonos de una relación multipolígono: anillos exteriores menos interiores."""
    rings = {"outer": [], "inner": []}
    for member in element.get("members", []):
        if member["type"] == "way" and member.get("geometry"):
            segment = line(member["geometry"])
            if segment:
                rings["inner" if member.get("role") == "inner" else "outer"].append(segment)
    if not rings["outer"]:
        return []
    outer = unary_union(list(polygonize(unary_union(rings["outer"]))))
    if rings["inner"]:
        outer = outer.difference(unary_union(list(polygonize(unary_union(rings["inner"])))))
    return [] if outer.is_empty else [outer]


def polygonal(geometry):
    fixed = shapely.make_valid(geometry)
    parts = [g for g in getattr(fixed, "geoms", [fixed]) if g.geom_type in ("Polygon", "MultiPolygon")]
    return unary_union(parts) if parts else None


def convert(name: str, document: dict) -> None:
    features, skipped = [], 0
    for element in document["elements"]:
        tags = element.get("tags", {})
        if element["type"] == "way":
            geometry = line(element.get("geometry", []))
            is_area = name == "cauces" and (tags.get("natural") == "water" or tags.get("waterway") == "riverbank")
            if geometry is not None and is_area:
                closed = geometry.is_closed and len(geometry.coords) >= 4
                geometry = polygonal(shapely.Polygon(geometry.coords)) if closed else None
            geometries = [geometry] if geometry is not None else []
        else:
            geometries = [g for g in (polygonal(a) for a in areas(element)) if g is not None]
        if not geometries:
            skipped += 1
        for geometry in geometries:
            geometry = shapely.set_precision(geometry, 1e-7)
            if geometry.is_empty or not geometry.is_valid:
                skipped += 1
                continue
            properties = {
                "osm_id": f"{element['type']}/{element['id']}",
                "tipo": tags.get("highway") if name == "vias" else tags.get("waterway") or tags.get("water") or tags.get("natural"),
                "nombre": tags.get("name"),
            }
            features.append({"type": "Feature", "properties": properties, "geometry": json.loads(shapely.to_geojson(geometry))})
    label = "red_vial" if name == "vias" else "cauces"
    path = OUT / f"{label}_osm_{date.today().isoformat()}.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    kinds = {}
    for feature in features:
        kinds[feature["properties"]["tipo"]] = kinds.get(feature["properties"]["tipo"], 0) + 1
    print(f"{path.name}: {len(features)} entidades, {path.stat().st_size / 1048576:.2f} MB, omitidas {skipped}")
    print("   ", dict(sorted(kinds.items(), key=lambda item: -item[1])))
    names = sorted({f["properties"]["nombre"] for f in features if name == "cauces" and f["properties"]["nombre"]})
    if names:
        print("    nombres de cauces:", names)


print("rectángulo consultado (S,O,N,E):", box)
for key, query in [(k, v) for k, v in QUERIES.items() if len(sys.argv) < 5 or k == sys.argv[4]]:
    convert(key, fetch(key, query))
