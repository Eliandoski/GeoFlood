"""Análisis declarado: entrenar con la provincia y evaluar en la ciudad (docs/mejora-del-modelo.md, sección 14).

La prueba es la del modelo 3 (mismas celdas de la ciudad, particiones, franja y sorteos). Cambia con qué se
entrena. No escribe en la base ni sustituye a ningún modelo. Necesita en `datos/provincia/` las teselas
Copernicus GLO-30 (`teselas/`), las vías y cauces de OpenStreetMap (`descargar_osm.py`) y los registros de la
SGR de la provincia (`inundaciones_sgr_provincia.geojson`). Desde la raíz:

    python scripts/analisis/provincia.py
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.merge import merge

sys.path.insert(0, str(Path(__file__).resolve().parent))

from algoritmos import CODES, DATA, load  # añade el backend a la ruta de importación
from app.geo import modeling
from app.geo.grid import GridSpec
from app.geo.terrain import NODATA, compute_terrain
from app.geo.variables import density_raster, distance_raster

PROVINCE = DATA / "provincia"
USED = ["elevacion", "pendiente", "twi", "spi", "dist_cauces", "dens_drenaje", "dist_vias", "dens_vial"]
CITY_BOX = (-79.74462, 0.86775, -79.61618, 1.01329)  # oeste, sur, este, norte: el del inventario original
RADIUS_M = 500.0
TILE_M = 10_000.0
NEAR_M, FAR_M = 200.0, 2000.0
REFERENCE_AUC, REFERENCE_BRIER = 0.7723, 0.2003
MINIMUM_GAIN, MINIMUM_DRAWS = 0.03, 8


def read_lines(pattern: str, epsg: int) -> np.ndarray:
    path = max(PROVINCE.glob(pattern))
    return np.asarray(gpd.read_file(path).to_crs(epsg).geometry.values, dtype=object)


def elevation_mosaic() -> Path:
    path = PROVINCE / "glo30_union.tif"
    if not path.exists():
        tiles = sorted((PROVINCE / "teselas").glob("*.tif"))
        with rasterio.open(tiles[0]) as first:
            profile = first.profile
        values, transform = merge(tiles, nodata=-32767)
        profile.update(
            driver="GTiff", height=values.shape[1], width=values.shape[2], transform=transform, nodata=-32767
        )
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(values)
    return path


class Layers:
    """Calcula las ocho variables con el código del servidor sobre cualquier cuadrícula."""

    def __init__(self, epsg: int):
        self.dem = elevation_mosaic()
        self.lines = {
            "cauces": read_lines("cauces_osm_*.geojson", epsg),
            "vias": read_lines("red_vial_osm_*.geojson", epsg),
        }
        self.trees = {name: shapely.STRtree(items) for name, items in self.lines.items()}

    def compute(self, spec: GridSpec, mask: np.ndarray) -> dict:
        result = {}
        for code, _, _, values, _ in compute_terrain(self.dem, spec, mask, 30, 2_500_000)[0]:
            result[code] = values
        window = shapely.box(*spec.bounds).buffer(RADIUS_M + 100)
        for name, distance_code, density_code in (
            ("cauces", "dist_cauces", "dens_drenaje"),
            ("vias", "dist_vias", "dens_vial"),
        ):
            result[distance_code] = distance_raster(spec, mask, self.lines[name])
            near = self.lines[name][self.trees[name].query(window, predicate="intersects")]
            if near.size:
                result[density_code] = density_raster(spec, mask, near, RADIUS_M)[0]
            else:
                result[density_code] = np.where(mask, 0.0, NODATA).astype("float32")
        return {c: np.where(result[c] == NODATA, np.nan, result[c].astype("float64")) for c in USED}

    def at_points(self, epsg: int, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Variables en la celda de 12,5 m de cada punto, calculadas por teselas de 10 km."""
        out = np.full((x.size, len(USED)), np.nan)
        keys = np.column_stack([np.floor(x / TILE_M), np.floor(y / TILE_M)]).astype("int64")
        tiles = np.unique(keys, axis=0)
        side = int(TILE_M / 12.5)
        for number, (i, j) in enumerate(tiles, 1):
            here = np.flatnonzero((keys[:, 0] == i) & (keys[:, 1] == j))
            spec = GridSpec(
                epsg, 12.5, i * TILE_M, j * TILE_M, (i + 1) * TILE_M, (j + 1) * TILE_M, side, side
            )
            columns = ((x[here] - spec.xmin) // 12.5).astype("int64")
            rows = ((spec.ymax - y[here]) // 12.5).astype("int64")
            mask = np.zeros(spec.shape, dtype=bool)
            mask[rows, columns] = True
            stack = self.compute(spec, mask)
            out[here] = np.column_stack([stack[c][rows, columns] for c in USED])
            if number % 10 == 0 or number == len(tiles):
                print(f"  variables de la provincia: tesela {number} de {len(tiles)}", flush=True)
        return out


def matched_pools(positive, roads, water, record_tree, city, seed: int):
    """Corrección de la sección 14: puntos cercanos con una distancia a vías parecida a la de la positiva."""
    road_tree = shapely.STRtree(roads)
    water_tree = shapely.STRtree(water)

    def road_distance(points):
        index, distance = road_tree.query_nearest(points, return_distance=True, all_matches=False)
        result = np.empty(len(points))
        result[index[0]] = distance
        return result

    wanted = road_distance(shapely.points(positive))
    rng = np.random.default_rng([seed, 2])
    pools = []
    for (px, py), target in zip(positive, wanted, strict=True):
        radius = np.sqrt(rng.uniform(NEAR_M**2, FAR_M**2, 20_000))
        angle = rng.uniform(0, 2 * np.pi, radius.size)
        xy = np.column_stack([px + radius * np.cos(angle), py + radius * np.sin(angle)])
        points = shapely.points(xy)
        keep = np.abs(road_distance(points) - target) <= max(10.0, 0.25 * target)
        keep &= ~shapely.contains(city, points)
        keep[record_tree.query(points, predicate="dwithin", distance=NEAR_M)[0]] = False
        keep[water_tree.query(points, predicate="intersects")[0]] = False
        pools.append(xy[keep])
    return pools


def province_samples(epsg: int, draws: int, seed: int, matched: bool = False):
    """Positivas fuera de la ciudad y, por sorteo, una negativa cercana a cada una.

    Sin `matched`, la negativa es un punto de una vía (diseño declarado, defectuoso). Con `matched`, un punto
    cuya distancia a vías se parece a la de su positiva.
    """
    frame = gpd.read_file(PROVINCE / "inundaciones_sgr_provincia.geojson")
    frame = frame[frame.geometry.notna()]
    west, south, east, north = CITY_BOX
    lon, lat = frame.geometry.x, frame.geometry.y
    outside = ~((lon >= west) & (lon <= east) & (lat >= south) & (lat <= north))
    everything = frame.to_crs(epsg).geometry
    xy = np.column_stack([everything.x, everything.y])
    cells = np.unique(np.floor(xy[outside.to_numpy()] / 12.5).astype("int64"), axis=0)
    positive = (cells + 0.5) * 12.5

    city = gpd.GeoSeries([shapely.box(*CITY_BOX).segmentize(0.01)], crs=4326).to_crs(epsg).iloc[0]
    roads = read_lines("red_vial_osm_*.geojson", epsg)
    vertices = shapely.get_coordinates(shapely.segmentize(roads, 50.0))
    vertex_tree = shapely.STRtree(shapely.points(vertices))
    record_tree = shapely.STRtree(shapely.points(xy))
    pools = []
    for px, py in [] if matched else positive:
        near = vertex_tree.query(shapely.Point(px, py), predicate="dwithin", distance=FAR_M)
        points = shapely.points(vertices[near])
        keep = np.hypot(*(vertices[near] - (px, py)).T) > NEAR_M
        keep &= ~shapely.contains(city, points)
        close = record_tree.query(points, predicate="dwithin", distance=NEAR_M)[0]
        keep[close] = False
        pools.append(vertices[np.sort(near[keep])])
    if matched:
        channels = read_lines("cauces_osm_*.geojson", epsg)
        water = channels[shapely.get_dimensions(channels) == 2]
        pools = matched_pools(positive, roads, water, record_tree, city, seed)
    has = np.array([len(pool) > 0 for pool in pools])
    positive = positive[has]
    pools = [pool for pool in pools if len(pool)]
    negatives = []
    for draw in range(draws):
        rng = np.random.default_rng([seed, draw, 1])
        negatives.append(np.array([pool[rng.integers(len(pool))] for pool in pools]))
    counts = {
        "registros_provincia": int(len(frame)),
        "registros_fuera_de_la_ciudad": int(outside.sum()),
        "celdas_positivas_fuera": int(cells.shape[0]),
        "positivas_con_negativa": int(positive.shape[0]),
    }
    return positive, negatives, counts


def main() -> None:
    spec, old, valid, records = load()
    options = modeling.Options()
    water = np.zeros(spec.shape, dtype=bool)

    # R0: el modelo 3 tal cual.
    result = modeling.train_susceptibility(spec, old, valid, water, records, options)
    r0 = [m for m in result["metrics"] if m["scope"] == "pooled"]
    summary = result["summary"]
    if (
        abs(summary["auc"]["mean"] - REFERENCE_AUC) > 5e-4
        or abs(summary["brier"]["mean"] - REFERENCE_BRIER) > 5e-4
    ):
        raise SystemExit("La referencia no reproduce el modelo 3: la comparación no sería válida.")
    print(f"R0 reproducido: AUC {summary['auc']['mean']} · Brier {summary['brier']['mean']}", flush=True)

    # Mismas celdas, particiones y sorteos que dentro de train_susceptibility.
    positive_mask, _ = modeling.positive_cells(spec, valid, water, records)
    rows, columns = np.nonzero(valid)
    x, y = modeling.cell_xy(spec, rows, columns)
    positive = np.flatnonzero(positive_mask[rows, columns])
    candidates = np.flatnonzero(modeling.distance_to_records(x, y, records) > options.exclusion_m)
    block_of, blocks = modeling.spatial_blocks(x, y, options.block_size_m)
    block_fold = modeling.assign_folds(
        np.bincount(block_of[positive], minlength=len(blocks)),
        np.bincount(block_of, minlength=len(blocks)),
        options.seed,
    )
    fold_of = block_fold[block_of]
    test_blocks = [blocks[block_fold == f] for f in range(modeling.FOLDS)]
    regions = [
        modeling.outside_buffer(x, y, b, options.block_size_m, options.buffer_m) for b in test_blocks
    ]
    draws = []
    for draw in range(options.repetitions):
        rng = np.random.default_rng([options.seed, draw])
        chosen = []
        for fold in range(modeling.FOLDS):
            wanted = int((fold_of[positive] == fold).sum()) * options.negative_ratio
            chosen.append(rng.choice(candidates[fold_of[candidates] == fold], size=wanted, replace=False))
        draws.append(np.sort(np.concatenate(chosen)))

    layers = Layers(spec.epsg)
    stack = layers.compute(spec, valid)
    for code in USED:
        both = valid & np.isfinite(stack[code])
        print(
            f"  ciudad {code}: sin dato {int((valid & ~np.isfinite(stack[code])).sum())} · "
            f"correlación con la actual {np.corrcoef(stack[code][both], old[code][both])[0, 1]:.3f}",
            flush=True,
        )
    features = np.column_stack([stack[c][rows, columns] for c in USED])
    finite = np.isfinite(features).all(axis=1)
    used_cells = np.unique(np.concatenate([positive, *draws]))
    if not finite[used_cells].all():
        raise SystemExit("Faltan variables en celdas de la prueba: la comparación no sería emparejada.")
    variables = []
    for fold in range(modeling.FOLDS):
        kept = modeling.select_variables(features[regions[fold] & finite], USED, options.vif_threshold)[0]
        variables.append([USED.index(c) for c in kept])
        print(f"  partición {fold}: variables {kept}")

    def prepare(matched: bool):
        outer_positive, outer_negative, counts = province_samples(
            spec.epsg, options.repetitions, options.seed, matched
        )
        print("provincia:", counts, flush=True)
        points = np.concatenate([outer_positive, *outer_negative])
        outer = layers.at_points(spec.epsg, points[:, 0], points[:, 1])
        complete = np.isfinite(outer).all(axis=1)
        n = outer_positive.shape[0]
        print(f"  puntos de la provincia sin alguna variable: {int((~complete).sum())} de {complete.size}")
        for label, part in (("positivas", slice(0, n)), ("negativas", slice(n, None))):
            medians = np.nanmedian(outer[part], axis=0)
            print(f"  medianas {label}:", dict(zip(USED, np.round(medians, 2).tolist(), strict=True)))
        return {"points": points, "outer": outer, "complete": complete, "n": n, "counts": counts}

    declared, corrected = prepare(False), prepare(True)

    def run(city: bool, data: dict | None):
        results = []
        for draw, negative in enumerate(draws):
            sample = np.concatenate([positive, negative])
            labels = np.concatenate([np.ones(positive.size), np.zeros(negative.size)])
            if data:
                n = data["n"]
                index = np.concatenate([np.arange(n), np.arange(n) + n * (draw + 1)])
                outer_labels = np.concatenate([np.ones(n), np.zeros(n)])
                points, outer, complete = data["points"], data["outer"], data["complete"]
            scores = np.full(sample.size, np.nan)
            for fold in range(modeling.FOLDS):
                test = fold_of[sample] == fold
                train = regions[fold][sample] & ~test
                use = variables[fold]
                parts_x, parts_y = [], []
                if city:
                    parts_x.append(features[np.ix_(sample[train], use)])
                    parts_y.append(labels[train])
                if data:
                    allowed = complete[index] & modeling.outside_buffer(
                        points[index, 0],
                        points[index, 1],
                        test_blocks[fold],
                        options.block_size_m,
                        options.buffer_m,
                    )
                    parts_x.append(outer[np.ix_(index[allowed], use)])
                    parts_y.append(outer_labels[allowed])
                booster = modeling._train(
                    np.concatenate(parts_x),
                    np.concatenate(parts_y),
                    [USED[i] for i in use],
                    options.seed + draw * 10 + fold,
                )
                scores[test] = modeling._predict(booster, features[np.ix_(sample[test], use)])
            results.append({"auc": modeling.auc_roc(labels, scores), "brier": modeling.brier(labels, scores)})
        return results

    runs = {
        "R0 modelo 3 (10 variables)": r0,
        "R1 solo ciudad (8 variables)": run(True, None),
        "R2 ciudad y provincia": run(True, declared),
        "R3 solo provincia": run(False, declared),
        "R2c ciudad y provincia, negativas corregidas": run(True, corrected),
        "R3c solo provincia, negativas corregidas": run(False, corrected),
    }
    report = {"datos": declared["counts"], "datos_corregidos": corrected["counts"]}
    for label, values in runs.items():
        auc = np.array([v["auc"] for v in values])
        score = float(np.mean([v["brier"] for v in values]))
        report[label] = {"auc": float(auc.mean()), "brier": score, "auc_por_sorteo": auc.tolist()}
        print(f"{label}: AUC {auc.mean():.4f} ({auc.min():.3f} a {auc.max():.3f}) · Brier {score:.4f}")
    for a, b in (("R2", "R0"), ("R2", "R1"), ("R1", "R0"), ("R3", "R0"), ("R2c", "R0"), ("R2c", "R1")):
        first = next(k for k in runs if k.split()[0] == a)
        second = next(k for k in runs if k.split()[0] == b)
        difference = np.array(report[first]["auc_por_sorteo"]) - np.array(report[second]["auc_por_sorteo"])
        wins = int((difference > 0).sum())
        met = bool(difference.mean() > MINIMUM_GAIN and wins >= MINIMUM_DRAWS)
        report[f"{a} menos {b}"] = {"diferencia": float(difference.mean()), "ganados": wins, "cumple": met}
        print(f"{a} menos {b}: {difference.mean():+.4f} · positiva en {wins} de {difference.size}")
    for key in ("R2 menos R0", "R2c menos R0"):
        print(f"Criterio ({key}):", "SE CUMPLE" if report[key]["cumple"] else "NO SE CUMPLE")
    out = DATA / "analisis_provincia_2026-12-09"
    out.mkdir(parents=True, exist_ok=True)
    (out / "resultado.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    assert set(USED) <= set(CODES)
    main()
