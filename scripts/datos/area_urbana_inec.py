"""Deriva el área urbana censal de la cabecera de Esmeraldas y la compara con el trazo y las inundaciones.

Uso: area_urbana_inec.py <sectores.gpkg> <carpeta_salida> <trazo.geojson> <inundaciones.geojson> <backend>
"""

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import pyogrio
import shapely

GPKG, OUT, DRAWN, FLOODS, BACKEND = (Path(a) for a in sys.argv[1:6])
CREDIT = "INEC, capa de sectores censales anonimizados con indicadores del Censo 2022 (CapaSectores.zip)."

frame = pyogrio.read_dataframe(GPKG, where="canton = '0801'").to_crs(32617)
urban = frame[(frame["parroquia"] == "080150") & (frame["sec_anm"].str[6:9] != "999")]
# Cierra rendijas de pocos metros entre sectores contiguos sin deformar el contorno.
union = shapely.union_all(urban.geometry.values).buffer(5, join_style="mitre").buffer(-5, join_style="mitre")
union = shapely.make_valid(union).simplify(1)
parts = sorted(getattr(union, "geoms", [union]), key=lambda g: -g.area)
kept = [p for p in parts if p.area >= 10_000]  # se descartan fragmentos menores de 1 ha
union = shapely.union_all(kept)
holes = sum(len(p.interiors) for p in getattr(union, "geoms", [union]))
geometry = gpd.GeoSeries([union], crs=32617).to_crs(4326).iloc[0]

OUT.mkdir(parents=True, exist_ok=True)
path = OUT / f"area_urbana_censal_INEC_2022_esmeraldas_{date.today().isoformat()}.geojson"
document = {"type": "FeatureCollection", "features": [{
    "type": "Feature",
    "properties": {
        "nombre": "Área urbana censal de la cabecera cantonal de Esmeraldas (parroquia 080150)",
        "fuente": CREDIT,
        "metodo": "Unión de los sectores de la parroquia 080150 excluidos los dispersos (zona 999); cierre de 5 m.",
        "advertencia": "Delimitación estadística derivada. NO es el límite urbano municipal oficial.",
    },
    "geometry": json.loads(shapely.to_geojson(geometry)),
}]}
path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

sys.path.insert(0, str(BACKEND))
from app.geo.grid import grid_for, perimeter_mask  # noqa: E402
from app.geo.vector import validate_vector  # noqa: E402

layer = validate_vector(path, "perimeter", Path(tempfile.mkdtemp()))
inec = layer.projected.geometry.iloc[0]
spec = grid_for(inec)
cells = int(perimeter_mask(spec, inec).sum())
print(f"{path.name}: VÁLIDO · {inec.area / 1e6:.2f} km² · {len(getattr(inec, 'geoms', [inec]))} parte(s) · huecos {holes} · {len(urban)} sectores · "
      f"población {urban['pob_t'].sum():,.0f} · cuadrícula {spec.width}×{spec.height} ({cells:,} celdas) · {path.stat().st_size / 1024:.0f} KB")
print("fragmentos descartados:", len(parts) - len(kept), "| áreas de las partes (km2):", [round(p.area / 1e6, 2) for p in getattr(inec, "geoms", [inec])][:8])

drawn = validate_vector(DRAWN, "perimeter", Path(tempfile.mkdtemp())).projected.geometry.iloc[0]
both = inec.intersection(drawn).area
print(f"\ntrazo: {drawn.area / 1e6:.2f} km² · el trazo cubre el {100 * both / inec.area:.1f} % del área INEC · "
      f"{(inec.difference(drawn)).area / 1e6:.2f} km² del INEC quedan fuera del trazo · {(drawn.difference(inec)).area / 1e6:.2f} km² del trazo no son área INEC")
for code, name in (("080168", "Vuelta Larga"), ("080166", "Tachina"), ("080163", "San Mateo")):
    parish = frame[frame["parroquia"] == code]
    dense = parish[parish.area < 0.5e6]
    shape = shapely.union_all(parish.geometry.values)
    inside = shape.intersection(drawn).area / 1e6
    print(f"parroquia {name}: {inside:.2f} km² dentro del trazo · sectores pequeños (<0,5 km²): {len(dense)} con {dense['pob_t'].sum():,.0f} habitantes, "
          f"{shapely.union_all(dense.geometry.values).intersection(drawn).area / 1e6 if len(dense) else 0:.2f} km² de ellos dentro del trazo")

floods = gpd.read_file(FLOODS).to_crs(32617)
for label, area in (("área INEC", inec), ("área INEC + 100 m", inec.buffer(100)), ("trazo", drawn), ("INEC ∪ trazo", inec.union(drawn))):
    print(f"inundaciones en {label}: {int(floods.intersects(area).sum())} de {len(floods)}")

preview = OUT / "comparacion.json"
preview.write_text(json.dumps({"inec": document, "trazo": json.loads(DRAWN.read_text(encoding='utf-8')), "inundaciones": json.loads(FLOODS.read_text(encoding='utf-8'))}), encoding="utf-8")
