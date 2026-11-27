"""Descarga las inundaciones del registro histórico SGR 2010-2020 en la zona y evalúa su calidad.

Uso: inventario_sgr.py <carpeta_cruda> <carpeta_salida> <perímetro.geojson> <backend>
"""

import json
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import numpy as np
from shapely.geometry import Point

RAW, OUT, PERIMETER, BACKEND = (Path(a) for a in sys.argv[1:5])
SERVICE = "https://ags.esri.co/arcgis/rest/services/LivingAtlas/REGISTRO_HISTORICO_EVENTOS_PELIGROSOS/MapServer/0/query"
BOX = "-79.74462,0.86775,-79.61618,1.01329"
FIELDS = (
    "OBJECTID,ID,EVENTO,FECHA_DEL_EVENTO,AÑO,CAUSA,DPA_DESCAN,DPA_DESPAR,COMUNIDAD_BARRIO_SECTOR,LATITUD,LONGITUD,"
    "FAMILIAS_AFECTADAS,PERSONAS_AFECTADAS_DIRECTAMENTE,VIVIENDAS_AFECTADAS,CALIFICACIÓN_DEL_EVENTO_PELIGRO"
)
CREDIT = "Secretaría de Gestión de Riesgos (SGR, 2023). Registro Histórico de Eventos Peligrosos 2010-2020."

client = httpx.Client(headers={"User-Agent": "geoflood-data-fetch/1.0"}, timeout=120)


def query(name: str, **params) -> list:
    features, offset = [], 0
    while True:
        response = client.get(
            SERVICE,
            params={"f": "json", "outFields": FIELDS, "outSR": 4326, "returnGeometry": "true", "orderByFields": "OBJECTID",
                    "resultOffset": offset, "resultRecordCount": 1000, **params},
        )
        response.raise_for_status()
        document = response.json()
        if "error" in document:
            raise SystemExit(f"El servicio respondió: {document['error']}")
        (RAW / f"{name}_{offset}.json").write_bytes(response.content)
        features += document["features"]
        if not document.get("exceededTransferLimit"):
            return features
        offset += len(document["features"])


in_box = query("zona", where="EVENTO='INUNDACIÓN'", geometry=BOX, geometryType="esriGeometryEnvelope", inSR=4326,
               spatialRel="esriSpatialRelIntersects")
in_canton = query("canton", where="EVENTO='INUNDACIÓN' AND DPA_DESCAN='ESMERALDAS'")

sys.path.insert(0, str(BACKEND))
from app.geo.common import reproject_geometry  # noqa: E402
from app.geo.vector import validate_vector  # noqa: E402

perimeter = validate_vector(PERIMETER, "perimeter", Path(tempfile.mkdtemp())).projected.geometry.iloc[0]


def as_date(value) -> str | None:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
    return str(value).strip() or None if value is not None else None


features = []
for item in in_box:
    a, g = item["attributes"], item.get("geometry")
    if not g:
        continue
    point = Point(round(g["x"], 7), round(g["y"], 7))
    inside = bool(perimeter.intersects(reproject_geometry(point, 4326, 32617)))
    features.append({
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [point.x, point.y]},
        "properties": {
            "id_registro": a.get("ID") or a.get("OBJECTID"),
            "evento": a.get("EVENTO"),
            "fecha": as_date(a.get("FECHA_DEL_EVENTO")),
            "anio": a.get("AÑO"),
            "causa": a.get("CAUSA"),
            "canton": a.get("DPA_DESCAN"),
            "parroquia": a.get("DPA_DESPAR"),
            "sector": a.get("COMUNIDAD_BARRIO_SECTOR"),
            "familias_afectadas": a.get("FAMILIAS_AFECTADAS"),
            "personas_afectadas": a.get("PERSONAS_AFECTADAS_DIRECTAMENTE"),
            "viviendas_afectadas": a.get("VIVIENDAS_AFECTADAS"),
            "dentro_del_perimetro_dibujado": inside,
            "fuente": CREDIT,
        },
    })

OUT.mkdir(parents=True, exist_ok=True)
path = OUT / f"inundaciones_sgr_2010_2023_zona_{date.today().isoformat()}.geojson"
path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=1), encoding="utf-8")

inside = [f for f in features if f["properties"]["dentro_del_perimetro_dibujado"]]
print(f"inundaciones en el rectángulo: {len(features)} · dentro del perímetro dibujado: {len(inside)} · en el cantón (atributo): {len(in_canton)}")
layer = validate_vector(path, "flood_inventory", Path(tempfile.mkdtemp()), 15000)
print(f"validación del servidor: VÁLIDO, {len(layer.wgs84)} puntos · {path.stat().st_size / 1024:.0f} KB")

for label, group in (("RECTÁNGULO", features), ("DENTRO DEL PERÍMETRO", inside)):
    props = [f["properties"] for f in group]
    coords = Counter(tuple(round(c, 5) for c in f["geometry"]["coordinates"]) for f in group)
    shared = sum(n for n in coords.values() if n > 1)
    xy = np.array([reproject_geometry(Point(f["geometry"]["coordinates"]), 4326, 32617).coords[0] for f in group])
    dates = sorted(p["fecha"] for p in props if p["fecha"])
    duplicates = Counter((p["fecha"], tuple(round(c, 4) for c in f["geometry"]["coordinates"])) for p, f in zip(props, group))
    clusters = []
    for pt in xy:
        if not any(np.hypot(*(pt - c)) < 100 for c in clusters):
            clusters.append(pt)
    print(f"\n== {label}: {len(group)}")
    print("fechas:", dates[0] if dates else None, "→", dates[-1] if dates else None, "· sin fecha:", sum(not p["fecha"] for p in props))
    print("por año:", dict(sorted(Counter(str(p["anio"]) for p in props).items())))
    print(f"ubicaciones distintas: {len(coords)} · registros que comparten coordenada exacta: {shared} · lugares separados ≥100 m: {len(clusters)}")
    print("coordenadas más repetidas:", coords.most_common(4))
    print("posibles duplicados (misma fecha y lugar):", sum(n - 1 for n in duplicates.values() if n > 1))
    print("causas:", Counter(p["causa"] for p in props).most_common(6))
    print("parroquias:", Counter(p["parroquia"] for p in props).most_common(8))
    decimals = Counter(min(len(str(f["geometry"]["coordinates"][0]).split(".")[-1]), len(str(f["geometry"]["coordinates"][1]).split(".")[-1])) for f in group)
    print("decimales de las coordenadas:", dict(sorted(decimals.items())))

gaps = []
for item in in_box:
    a, g = item["attributes"], item.get("geometry")
    try:
        lat, lon = float(str(a["LATITUD"]).replace(",", ".")), float(str(a["LONGITUD"]).replace(",", "."))
        gaps.append(((lon - g["x"]) ** 2 + (lat - g["y"]) ** 2) ** 0.5 * 111_000)
    except (TypeError, ValueError, KeyError):
        pass
if gaps:
    print(f"\ndiferencia entre columnas LATITUD/LONGITUD y la geometría: mediana {np.median(gaps):.0f} m, máx {max(gaps):.0f} m ({len(gaps)} comparados)")
print("sectores de ejemplo:", [f["properties"]["sector"] for f in inside[:10]])
