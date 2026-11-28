import zipfile

import geopandas as gpd
import pytest
from conftest import SAMPLES, SQUARE, polygon, write_geojson
from shapely.geometry import LineString, Point, Polygon

from app.geo.common import ValidationFailure
from app.geo.vector import feature_records, validate_vector


def rejected(path, category, tmp_path) -> str:
    with pytest.raises(ValidationFailure) as error:
        validate_vector(path, category, tmp_path)
    return error.value.code


def test_perimeter_geojson_is_accepted_and_reprojected(tmp_path):
    layer = validate_vector(write_geojson(tmp_path / "p.geojson", [polygon()]), "perimeter", tmp_path)
    assert layer.projected.crs.to_epsg() == 32617
    assert layer.wgs84.crs.to_epsg() == 4326
    assert layer.info["area_km2"] == pytest.approx(4.9, abs=0.1)
    assert [w["code"] for w in layer.warnings] == ["crs_assumed"]
    assert not layer.is_test_material


def test_synthetic_sample_is_marked_as_test_material(tmp_path):
    layer = validate_vector(SAMPLES / "PRUEBA_sintetica_perimetro.geojson", "perimeter", tmp_path)
    assert layer.is_test_material


def test_self_intersection_is_rejected_with_reason(tmp_path):
    with pytest.raises(ValidationFailure) as error:
        validate_vector(SAMPLES / "PRUEBA_invalida_autointerseccion.geojson", "perimeter", tmp_path)
    assert error.value.code == "invalid_geometry"
    assert "se cruza consigo mismo [" in error.value.errors[0]["message"]


def test_perimeter_must_be_polygonal(tmp_path):
    line = {"type": "LineString", "coordinates": SQUARE}
    assert rejected(write_geojson(tmp_path / "l.geojson", [line]), "perimeter", tmp_path) == "geometry_type"


def test_projected_coordinates_without_crs_are_rejected(tmp_path):
    ring = [[648000, 105000], [650000, 105000], [650000, 107000], [648000, 105000]]
    path = write_geojson(tmp_path / "utm.geojson", [polygon(ring)])
    assert rejected(path, "perimeter", tmp_path) == "crs_unidentifiable"


def test_projected_geojson_with_declared_crs_is_accepted(tmp_path):
    ring = [[648000, 105000], [650000, 105000], [650000, 107000], [648000, 107000], [648000, 105000]]
    path = write_geojson(tmp_path / "utm.geojson", [polygon(ring)], crs="urn:ogc:def:crs:EPSG::32617")
    layer = validate_vector(path, "perimeter", tmp_path)
    assert layer.crs_original == "EPSG:32617"
    assert layer.projected.geometry.iloc[0].area == pytest.approx(4e6)


def test_perimeter_far_from_esmeraldas_is_rejected(tmp_path):
    ring = [[-78.5, -0.2], [-78.48, -0.2], [-78.48, -0.18], [-78.5, -0.2]]
    path = write_geojson(tmp_path / "quito.geojson", [polygon(ring)])
    assert rejected(path, "perimeter", tmp_path) == "outside_area"


def test_implausibly_small_perimeter_is_rejected(tmp_path):
    ring = [[-79.65, 0.96], [-79.6499, 0.96], [-79.6499, 0.9601], [-79.65, 0.96]]
    path = write_geojson(tmp_path / "chico.geojson", [polygon(ring)])
    assert rejected(path, "perimeter", tmp_path) == "implausible_area"


def test_several_polygons_are_dissolved(tmp_path):
    other = [[-79.63, 0.95], [-79.62, 0.95], [-79.62, 0.96], [-79.63, 0.96], [-79.63, 0.95]]
    layer = validate_vector(write_geojson(tmp_path / "dos.geojson", [polygon(), polygon(other)]), "perimeter", tmp_path)
    assert len(layer.wgs84) == 1 and layer.info["parts"] == 2
    assert {w["code"] for w in layer.warnings} >= {"dissolved", "multipart"}


@pytest.mark.parametrize("content", ["no soy json", '{"type": "Otro"}', "<OGRVRTDataSource></OGRVRTDataSource>"])
def test_non_geojson_content_is_rejected(tmp_path, content):
    path = tmp_path / "x.geojson"
    path.write_text(content, encoding="utf-8")
    assert rejected(path, "perimeter", tmp_path) == "unreadable"


def test_empty_layer_is_rejected(tmp_path):
    assert rejected(write_geojson(tmp_path / "v.geojson", []), "perimeter", tmp_path) in ("empty_layer", "no_geometry")


def test_feature_without_geometry_is_rejected(tmp_path):
    path = write_geojson(tmp_path / "n.geojson", [polygon(), None])
    assert rejected(path, "perimeter", tmp_path) == "empty_geometry"


@pytest.mark.parametrize(
    "category,geometry",
    [
        ("flood_inventory", Point(-79.65, 0.96)),
        ("waterways", LineString([(-79.66, 0.95), (-79.64, 0.97)])),
        ("road_network", LineString([(-79.66, 0.95), (-79.64, 0.95)])),
    ],
)
def test_other_categories_from_geopackage(tmp_path, category, geometry):
    path = tmp_path / "capa.gpkg"
    gpd.GeoDataFrame({"fid_texto": ["a"], "valor": [1.5]}, geometry=[geometry], crs=4326).to_file(path, driver="GPKG")
    layer = validate_vector(path, category, tmp_path)
    record = next(iter(feature_records(layer)))
    assert record["properties"] == {"fid_texto": "a", "valor": 1.5}
    assert record["geometry"]["type"] == geometry.geom_type


def test_road_network_rejects_polygons(tmp_path):
    path = tmp_path / "vial.gpkg"
    gpd.GeoDataFrame(geometry=[Polygon(SQUARE)], crs=4326).to_file(path, driver="GPKG")
    assert rejected(path, "road_network", tmp_path) == "geometry_type"


def test_geopackage_with_two_layers_is_rejected(tmp_path):
    path = tmp_path / "dos.gpkg"
    frame = gpd.GeoDataFrame(geometry=[Polygon(SQUARE)], crs=4326)
    frame.to_file(path, layer="uno", driver="GPKG")
    frame.to_file(path, layer="dos", driver="GPKG")
    assert rejected(path, "perimeter", tmp_path) == "layer_count"


def _zip_shapefile(tmp_path, skip=(), crs=32617):
    source = tmp_path / "shp"
    source.mkdir()
    frame = gpd.GeoDataFrame({"n": [1]}, geometry=[Polygon(SQUARE)], crs=4326).to_crs(crs)
    frame.to_file(source / "perimetro.shp")
    archive = tmp_path / "perimetro.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for part in source.iterdir():
            if part.suffix not in skip:
                z.write(part, f"entrega/{part.name}")
    return archive


def test_zipped_shapefile_is_accepted(tmp_path):
    layer = validate_vector(_zip_shapefile(tmp_path), "perimeter", tmp_path)
    assert layer.crs_original == "EPSG:32617"


def test_shapefile_without_prj_is_rejected(tmp_path):
    assert rejected(_zip_shapefile(tmp_path, skip=(".prj",)), "perimeter", tmp_path) == "crs_missing"


def test_shapefile_without_dbf_is_rejected(tmp_path):
    assert rejected(_zip_shapefile(tmp_path, skip=(".dbf",)), "perimeter", tmp_path) == "shapefile_incomplete"
