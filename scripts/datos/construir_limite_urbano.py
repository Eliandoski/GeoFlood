"""Reconstruye los contornos del suelo urbano (PUGS 2024) a partir de `vertices_limite_urbano.csv`.

Un contorno empieza en un vértice y termina donde su coordenada se repite. El PDF municipal NO declara
el sistema de referencia: se adopta WGS 84 / UTM 17 S (EPSG:32717) porque es el que mejor encaja con la
red vial de OpenStreetMap (este script lo comprueba contra PSAD56). Las salidas son reconstrucciones
pendientes de confirmación por el GAD. Desde la raíz del repositorio:

    python scripts/datos/construir_limite_urbano.py datos/limite_urbano datos/openstreetmap/red_vial_osm_....geojson
"""

import csv
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.geometry.polygon import orient
from shapely.validation import explain_validity

SOURCE_EPSG = 32717
PSAD56_EPSG = 24877  # PSAD56 / UTM 17 S
SOURCE = "GAD Municipal de Esmeraldas, reforma de la ordenanza PDyOT-PUGS 2024 (02-11-2024), Cuadro 15."
WARNING = (
    "Reconstrucción a partir del Cuadro 15; no es la cartografía oficial. "
    "El sistema de referencia (EPSG:32717) se dedujo y está pendiente de confirmación por el GAD."
)


def read_vertices(path):
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    numbers = [int(r["punto"]) for r in rows]
    if numbers != list(range(1, len(rows) + 1)):
        raise SystemExit("La numeración de los vértices no es consecutiva desde 1.")
    return np.array([(float(r["este"]), float(r["norte"])) for r in rows])


def split_rings(xy):
    """Devuelve [(primer_punto, último_punto)]. Falla si algún contorno no cierra."""
    rings, start = [], 0
    while start < len(xy):
        end = next((i for i in range(start + 3, len(xy)) if (xy[i] == xy[start]).all()), None)
        if end is None:
            raise SystemExit(f"El contorno que empieza en el punto {start + 1} no cierra.")
        rings.append((start + 1, end + 1))
        start = end + 1
    return rings


def build(xy):
    rings = split_rings(xy)
    polygons = [Polygon(xy[a - 1 : b]) for a, b in rings]
    for (a, b), polygon in zip(rings, polygons, strict=True):
        if not polygon.is_valid:
            raise SystemExit(f"Contorno {a}-{b} no válido: {explain_validity(polygon)}")
    main = int(np.argmax([p.area for p in polygons]))
    frame = gpd.GeoDataFrame(
        {
            "contorno": range(1, len(rings) + 1),
            "punto_inicial": [a for a, _ in rings],
            "punto_final": [b for _, b in rings],
            "area_ha": [round(p.area / 1e4, 2) for p in polygons],
            "es_principal": [i == main for i in range(len(rings))],
            "fuente": SOURCE,
            "advertencia": WARNING,
        },
        geometry=polygons,
        crs=SOURCE_EPSG,
    )
    return frame, main


def write_geojson(frame, path):
    """GeoJSON según RFC 7946: WGS 84, 8 decimales y anillos exteriores en sentido antihorario."""
    features = []
    for record in frame.to_crs(4326).to_dict("records"):
        geometry = orient(shapely.transform(record.pop("geometry"), lambda c: np.round(c, 8)), sign=1.0)
        features.append({"type": "Feature", "properties": record, "geometry": mapping(geometry)})
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8"
    )


def road_fit(xy, roads_path, distance=15.0, reach=600, step=25):
    """Fracción de vértices a menos de `distance` m de una vía, con el datum supuesto y desplazando."""
    roads = gpd.read_file(roads_path).to_crs(SOURCE_EPSG)
    west, south, east, north = roads.total_bounds
    xy = xy[(xy[:, 0] > west) & (xy[:, 0] < east) & (xy[:, 1] > south) & (xy[:, 1] < north)]
    tree = shapely.STRtree(shapely.get_parts(roads.geometry.values))

    def score(points):
        found, _ = tree.query(shapely.points(points), predicate="dwithin", distance=distance)
        return len(np.unique(found)) / len(points)

    shifted = Transformer.from_crs(PSAD56_EPSG, SOURCE_EPSG, always_xy=True).transform(xy[:, 0], xy[:, 1])
    psad56 = np.column_stack(shifted)
    offsets = range(-reach, reach + 1, step)
    best = max((score(xy + (dx, dy)), dx, dy) for dx in offsets for dy in offsets)
    print(f"vértices comparados con vías: {len(xy)} · a menos de {distance:g} m")
    print(f"  WGS 84 / UTM 17 S: {score(xy):.3f}")
    print(
        f"  PSAD56 / UTM 17 S: {score(psad56):.3f} (desplazamiento medio {np.round(np.median(psad56 - xy, axis=0))} m)"
    )
    print(f"  mejor desplazamiento de prueba: dx={best[1]} dy={best[2]} m ({best[0]:.3f})")
    if (best[1], best[2]) != (0, 0):
        raise SystemExit("El encaje máximo no está en el desplazamiento cero: revisar el sistema de referencia.")


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    xy = read_vertices(folder / "vertices_limite_urbano.csv")
    frame, main_index = build(xy)
    principal = frame.iloc[[main_index]].copy()
    principal["nombre"] = "Límite urbano de la cabecera cantonal de Esmeraldas (reconstrucción)"

    gpkg = folder / "limite_urbano_reconstruccion_epsg32717.gpkg"
    gpkg.unlink(missing_ok=True)
    frame.to_file(gpkg, layer="contornos", driver="GPKG", engine="pyogrio")
    principal.to_file(gpkg, layer="cabecera_cantonal", driver="GPKG", engine="pyogrio")

    write_geojson(principal, folder / "limite_cabecera_reconstruccion_wgs84.geojson")
    write_geojson(frame, folder / "suelo_urbano_contornos_reconstruccion_wgs84.geojson")

    union = shapely.union_all(frame.geometry.values)
    overlap = frame.area.sum() - union.area
    print(f"contornos: {len(frame)} · vértices usados: {len(xy)} · todos válidos y cerrados")
    print(f"principal: contorno {main_index + 1} · {principal.geometry.area.iloc[0] / 1e4:.2f} ha")
    print(f"suma de contornos: {frame.area.sum() / 1e4:.2f} ha · superposición: {overlap / 1e4:.4f} ha")
    print("multipolígono de los 36 contornos válido:", MultiPolygon(list(frame.geometry)).is_valid)
    if len(sys.argv) == 3:
        road_fit(xy, sys.argv[2])


if __name__ == "__main__":
    main()
