"""Servicios WMS y WFS: solo lo publicado, orden de ejes, errores e interoperabilidad con GDAL."""

import os
import socket
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from test_api import Keys, Runner
from test_modeling import SPEC

from app import ogc
from app.auth import TokenVerifier
from app.geo.classify import write_classes
from app.geo.common import sha256_file
from app.geo.variables import CLASS_COLOURS
from app.main import create_app

NS = {
    "wms": "http://www.opengis.net/wms",
    "wfs": "http://www.opengis.net/wfs/2.0",
    "gml": "http://www.opengis.net/gml/3.2",
    "gf": ogc.NAMESPACE,
}
VERSION = str(uuid.UUID(int=7))
VECTOR = "capa_" + VERSION.replace("-", "")
ROADS = [
    {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [[-79.655, 0.965], [-79.645, 0.965]]},
        "properties": {"index": 0},
    },
    {
        "type": "Feature",
        "geometry": {
            "type": "MultiPolygon",
            "coordinates": [
                [
                    [[-79.652, 0.955], [-79.648, 0.955], [-79.648, 0.959], [-79.652, 0.959], [-79.652, 0.955]],
                    [[-79.651, 0.956], [-79.649, 0.956], [-79.649, 0.958], [-79.651, 0.956]],
                ]
            ],
        },
        "properties": {"index": 1},
    },
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-79.658, 0.952]}, "properties": {"index": 2}},
]


@pytest.fixture
def site(settings, gateway, tmp_path):
    return build_site(settings, gateway, tmp_path)


def build_site(settings, gateway, tmp_path):
    """Aplicación con un mapa y una capa publicados (también la usa el servidor de la prueba externa)."""
    ogc._geometry_cache.clear()
    classes = np.zeros(SPEC.shape, dtype="uint8")
    classes[:120] = 1
    classes[120:] = 5
    path = tmp_path / "clases.tif"
    write_classes(SPEC, classes, path, {})
    gateway.put("models/m/clases.tif", path)
    asset = {"bucket": "geodata", "object_path": "models/m/clases.tif", "sha256": sha256_file(path), "breaks": [0] * 6}
    with rasterio.open(path) as dataset:
        west, south, east, north = rasterio.warp.transform_bounds(dataset.crs, "EPSG:4326", *dataset.bounds)
    state = {
        "map": {"model_id": "m", "preview_bounds": [west, south, east, north]},
        "layers": [
            {
                "version_id": VERSION,
                "layer_name": "Vías <principales> & otras",
                "category": "road_network",
                "version_number": 2,
                "source_name": "Fuente",
                "license_terms": "ODbL",
                "extent_wgs84": [-79.658, 0.952, -79.645, 0.965],
            }
        ],
    }
    pages = {-1: {"features": ROADS[:2], "next": 1}, 1: {"features": ROADS[2:], "next": None}}
    original = gateway.rpc

    def rpc(name, params=None):
        original(name, params)
        if name == "published_map":
            return state["map"]
        if name == "published_layers":
            return state["layers"]
        if name == "published_layer_geojson":
            return pages[params["p_after"]]
        return None

    def select(table, params):
        if table == "models":
            return [{"number": 1, "finished_at": None, "summary": {"target": {"met": True}}}]
        return [asset]

    gateway.rpc, gateway.select = rpc, select
    app = create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), Runner())
    app.state.model_files.directory = tmp_path / "cache"
    return app, state, (west, south, east, north)


def get(client, service, **query):
    return client.get(f"/ogc/{service}", params={"SERVICE": service.upper()} | query)


def png(response):
    assert response.status_code == 200 and response.headers["content-type"] == "image/png", response.text
    with MemoryFile(response.content) as memory, memory.open() as image:
        return image.read()


def test_capabilities_list_only_published_layers_without_a_session(site):
    app, state, _ = site
    client = TestClient(app)
    wms = ET.fromstring(get(client, "wms", REQUEST="GetCapabilities").content)
    names = [e.text for e in wms.iter(f"{{{NS['wms']}}}Name")]
    assert names == ["WMS", "susceptibilidad", VECTOR]
    assert "Vías <principales> & otras (versión 2)" in [e.text for e in wms.iter(f"{{{NS['wms']}}}Title")]
    wfs = ET.fromstring(get(client, "wfs", REQUEST="GetCapabilities").content)
    assert [e.text for e in wfs.findall(".//wfs:FeatureType/wfs:Name", NS)] == [
        "gf:susceptibilidad",
        f"gf:{VECTOR}",
    ]
    # Al retirar la publicación desaparece de inmediato.
    state["map"], state["layers"] = None, []
    assert [e.text for e in ET.fromstring(get(client, "wms", REQUEST="GetCapabilities").content).iter(
        f"{{{NS['wms']}}}Name")] == ["WMS"]  # fmt: skip
    gone = get(client, "wfs", REQUEST="GetFeature", TYPENAMES=VECTOR)
    assert gone.status_code == 400 and "no está publicada" in gone.text


def test_map_images_respect_the_axis_order_of_each_version(site):
    app, _, (west, south, east, north) = site
    client = TestClient(app)
    common = {"REQUEST": "GetMap", "LAYERS": "susceptibilidad", "WIDTH": 64, "HEIGHT": 64, "TRANSPARENT": "TRUE"}
    lonlat = f"{west},{south},{east},{north}"
    images = [
        png(get(client, "wms", VERSION="1.3.0", CRS="CRS:84", BBOX=lonlat, **common)),
        png(get(client, "wms", VERSION="1.3.0", CRS="EPSG:4326", BBOX=f"{south},{west},{north},{east}", **common)),
        png(get(client, "wms", VERSION="1.1.1", SRS="EPSG:4326", BBOX=lonlat, **common)),
    ]
    assert all(np.array_equal(images[0], other) for other in images[1:])
    image = images[0]
    # Arriba la clase 1 y abajo la clase 5, con los colores del visor.
    assert image[:3, 10, 32].tolist() == CLASS_COLOURS[0].tolist() and image[3, 10, 32] == 255
    assert image[:3, 54, 32].tolist() == CLASS_COLOURS[4].tolist()
    x, y = rasterio.warp.transform("EPSG:4326", "EPSG:3857", [west, east], [south, north])
    mercator = png(get(client, "wms", VERSION="1.3.0", CRS="EPSG:3857", BBOX=f"{x[0]},{y[0]},{x[1]},{y[1]}", **common))
    assert (mercator[3] > 0).mean() > 0.95


def test_vector_layers_are_drawn_over_a_background(site):
    app, _, _ = site
    client = TestClient(app)
    query = {
        "REQUEST": "GetMap",
        "VERSION": "1.3.0",
        "CRS": "CRS:84",
        "BBOX": "-79.66,0.95,-79.64,0.97",
        "WIDTH": 200,
        "HEIGHT": 200,
        "LAYERS": VECTOR,
    }
    clear = png(get(client, "wms", TRANSPARENT="TRUE", **query))
    assert clear[3, 50, 100] > 0 and clear[3, 5, 5] == 0  # la vía pasa por la fila 50
    assert clear[3, 180, 20] > 0  # el punto
    white = png(get(client, "wms", **query))
    assert white[:, 5, 5].tolist() == [255, 255, 255, 255]
    grey = png(get(client, "wms", BGCOLOR="0x808080", **query))
    assert grey[:3, 5, 5].tolist() == [128, 128, 128]
    both = png(get(client, "wms", **(query | {"LAYERS": f"susceptibilidad,{VECTOR}"})))
    assert both[3].min() == 255


@pytest.mark.parametrize(
    "change,code",
    [
        ({"LAYERS": "otra"}, "LayerNotDefined"),
        ({"LAYERS": ""}, "LayerNotDefined"),
        ({"FORMAT": "image/jpeg"}, "InvalidFormat"),
        ({"CRS": "EPSG:32617"}, "InvalidCRS"),
        ({"WIDTH": "mucho"}, "InvalidParameterValue"),
        ({"WIDTH": "5000"}, "InvalidParameterValue"),
        ({"BBOX": "1,2,3"}, "InvalidParameterValue"),
        ({"BBOX": "nan,0,1,1"}, "InvalidParameterValue"),
        ({"BBOX": "1,1,0,0"}, "InvalidParameterValue"),
        ({"BGCOLOR": "rojo"}, "InvalidParameterValue"),
        ({"REQUEST": "GetLegendGraphic"}, "OperationNotSupported"),
        ({"SERVICE": "WCS"}, "InvalidParameterValue"),
    ],
)
def test_wms_reports_bad_requests_as_ogc_exceptions(site, change, code):
    app, _, _ = site
    query = {
        "SERVICE": "WMS",
        "REQUEST": "GetMap",
        "VERSION": "1.3.0",
        "CRS": "CRS:84",
        "BBOX": "-79.66,0.95,-79.64,0.97",
        "WIDTH": "10",
        "HEIGHT": "10",
        "LAYERS": VECTOR,
    }
    response = TestClient(app).get("/ogc/wms", params=query | change)
    assert response.status_code == 400
    assert ET.fromstring(response.content)[0].attrib["code"] == code


INFO_QUERY = {
    "REQUEST": "GetFeatureInfo",
    "VERSION": "1.3.0",
    "CRS": "CRS:84",
    "BBOX": "-79.66,0.95,-79.64,0.97",
    "WIDTH": 200,
    "HEIGHT": 200,
    "LAYERS": VECTOR,
    "QUERY_LAYERS": VECTOR,
    "INFO_FORMAT": "application/json",
}


def test_feature_info_is_announced_and_returns_what_lies_under_the_pixel(site):
    app, _, (west, south, east, north) = site
    client = TestClient(app)
    capabilities = ET.fromstring(get(client, "wms", REQUEST="GetCapabilities").content)
    assert capabilities.find(".//wms:GetFeatureInfo/wms:Format", NS).text == "text/plain"
    assert {layer.attrib["queryable"] for layer in capabilities.findall(".//wms:Layer[@queryable]", NS)} == {"1"}
    # La vía pasa por la fila 50 (latitud 0,965); el mismo píxel que dibuja GetMap.
    road = get(client, "wms", I=100, J=50, **INFO_QUERY).json()
    assert [f["properties"] for f in road["features"]] == [{"capa": VECTOR, "index": 0}]
    assert road["features"][0]["id"] == f"{VECTOR}.1"
    # Un píxel alejado de toda entidad devuelve una colección vacía.
    assert get(client, "wms", I=5, J=5, **INFO_QUERY).json()["features"] == []
    # El polígono tiene un hueco: dentro del hueco no hay nada; entre el hueco y el borde, sí.
    assert get(client, "wms", I=100, J=130, **INFO_QUERY).json()["features"] == []
    assert get(client, "wms", I=82, J=130, **INFO_QUERY).json()["features"][0]["properties"]["index"] == 1

    # El mapa publicado responde con su clase: arriba «Muy baja», abajo «Muy alta».
    box = {"BBOX": f"{west},{south},{east},{north}", "WIDTH": 100, "HEIGHT": 100}
    layers = {"LAYERS": "susceptibilidad", "QUERY_LAYERS": "susceptibilidad"}
    upper = get(client, "wms", I=50, J=10, **(INFO_QUERY | box | layers)).json()["features"][0]["properties"]
    lower = get(client, "wms", I=50, J=90, **(INFO_QUERY | box | layers)).json()["features"][0]["properties"]
    assert (upper["clase"], lower["clase"]) == (1, 5) and upper["nombre"] == "Muy baja"


def test_feature_info_plain_text_axis_order_and_mercator(site):
    app, _, _ = site
    client = TestClient(app)
    plain = get(client, "wms", I=100, J=50, **(INFO_QUERY | {"INFO_FORMAT": "text/plain"}))
    assert plain.headers["content-type"].startswith("text/plain")
    assert plain.text == f"Capa: {VECTOR}\n  index: 0\n"
    empty = get(client, "wms", I=5, J=5, **(INFO_QUERY | {"INFO_FORMAT": "text/plain"}))
    assert empty.text.startswith("Sin entidades")
    # WMS 1.1.1 usa X y Y, SRS y longitud, latitud; WMS 1.3.0 con EPSG:4326 usa latitud, longitud.
    old = {"VERSION": "1.1.1", "SRS": "EPSG:4326"}
    assert get(client, "wms", X=100, Y=50, **(INFO_QUERY | old)).json()["features"][0]["properties"]["index"] == 0
    swapped = {"CRS": "EPSG:4326", "BBOX": "0.95,-79.66,0.97,-79.64"}
    assert get(client, "wms", I=100, J=50, **(INFO_QUERY | swapped)).json()["features"][0]["properties"]["index"] == 0
    x, y = rasterio.warp.transform("EPSG:4326", "EPSG:3857", [-79.66, -79.64], [0.95, 0.97])
    projected = {"CRS": "EPSG:3857", "BBOX": f"{x[0]},{y[0]},{x[1]},{y[1]}"}
    found = get(client, "wms", I=100, J=50, **(INFO_QUERY | projected)).json()["features"]
    assert [f["properties"]["index"] for f in found] == [0]


@pytest.mark.parametrize(
    "change",
    [
        {"QUERY_LAYERS": "otra"},
        {"QUERY_LAYERS": ""},
        {"INFO_FORMAT": "text/html"},
        {"I": "x"},
        {"J": "200"},
        {"I": "-1"},
        {"FEATURE_COUNT": "0"},
        {"CRS": "EPSG:32617"},
    ],
)
def test_feature_info_reports_bad_requests_as_ogc_exceptions(site, change):
    app, _, _ = site
    response = get(TestClient(app), "wms", **({"I": 10, "J": 10} | INFO_QUERY | change))
    assert response.status_code == 400
    assert ET.fromstring(response.content)[0].tag.endswith("ServiceException")


def test_features_come_as_gml_and_geojson_with_filter_and_paging(site):
    app, _, _ = site
    client = TestClient(app)
    base = {"REQUEST": "GetFeature", "TYPENAMES": f"gf:{VECTOR}"}
    response = get(client, "wfs", **base)
    assert response.headers["content-type"].startswith("application/gml+xml")
    tree = ET.fromstring(response.content)
    assert tree.attrib["numberMatched"] == "3" and len(tree.findall("wfs:member", NS)) == 3
    # Por defecto, latitud y después longitud.
    assert tree.find(".//gml:LineString/gml:posList", NS).text == "0.965 -79.655 0.965 -79.645"
    assert tree.find(".//gml:MultiSurface//gml:interior", NS) is not None
    assert tree.find(".//gml:Point/gml:pos", NS).text == "0.952 -79.658"
    crs84 = ET.fromstring(get(client, "wfs", SRSNAME=ogc.CRS84, **base).content)
    assert crs84.find(".//gml:Point/gml:pos", NS).text == "-79.658 0.952"

    body = get(client, "wfs", OUTPUTFORMAT="application/json", STARTINDEX=1, COUNT=1, **base).json()
    assert (body["numberMatched"], body["numberReturned"]) == (3, 1)
    assert body["features"][0]["id"] == f"{VECTOR}.2"
    assert body["features"][0]["geometry"]["coordinates"][0][0][0] == [-79.652, 0.955]
    inside = get(client, "wfs", OUTPUTFORMAT="geojson", BBOX="0.951,-79.659,0.953,-79.657", **base).json()
    assert [f["properties"]["index"] for f in inside["features"]] == [2]
    same = get(client, "wfs", OUTPUTFORMAT="geojson", BBOX=f"-79.659,0.951,-79.657,0.953,{ogc.CRS84}", **base).json()
    assert same["features"] == inside["features"]
    hits = ET.fromstring(get(client, "wfs", RESULTTYPE="hits", **base).content)
    assert hits.attrib["numberMatched"] == "3" and hits.attrib["numberReturned"] == "0"


def test_the_published_map_is_offered_as_class_polygons(site):
    app, _, _ = site
    body = get(
        TestClient(app), "wfs", REQUEST="GetFeature", TYPENAMES="susceptibilidad", OUTPUTFORMAT="application/json"
    ).json()
    assert sorted(f["properties"]["clase"] for f in body["features"]) == [1, 5]
    gml = ET.fromstring(get(TestClient(app), "wfs", REQUEST="GetFeature", TYPENAMES="susceptibilidad").content)
    assert [e.text for e in gml.findall(".//gf:nombre", NS)] == ["Muy baja", "Muy alta"]


def test_schema_describes_each_type(site):
    app, _, _ = site
    response = get(TestClient(app), "wfs", REQUEST="DescribeFeatureType")
    text = response.text
    assert 'name="susceptibilidad"' in text and f'name="{VECTOR}"' in text
    assert 'name="clase" type="xsd:int"' in text and "gml:SurfacePropertyType" in text
    ET.fromstring(response.content)


@pytest.mark.parametrize(
    "change",
    [
        {"TYPENAMES": ""},
        {"TYPENAMES": f"{VECTOR},susceptibilidad"},
        {"TYPENAMES": "nada"},
        {"OUTPUTFORMAT": "application/pdf"},
        {"SRSNAME": "EPSG:32617"},
        {"COUNT": "-1"},
        {"BBOX": "a,b,c,d"},
        {"REQUEST": "Transaction"},
        {"SERVICE": "WMS"},
    ],
)
def test_wfs_reports_bad_requests_as_ogc_exceptions(site, change):
    app, _, _ = site
    query = {"SERVICE": "WFS", "REQUEST": "GetFeature", "TYPENAMES": VECTOR}
    response = TestClient(app).get("/ogc/wfs", params=query | change)
    assert response.status_code == 400 and "ExceptionReport" in response.text


def test_public_addresses_use_https_behind_the_proxy(site):
    app, _, _ = site
    response = TestClient(app).get("/ogc/wms?service=WMS&request=GetCapabilities", headers={"host": "geoflood.example"})
    assert 'xlink:href="https://geoflood.example/ogc/wms?"' in response.text


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


SERVER = """
import sys, pytest, uvicorn
sys.path[:0] = [sys.argv[3]]
import test_ogc
from conftest import FakeGateway
from app.config import Settings
from pathlib import Path
root = Path(sys.argv[2])
settings = Settings(_env_file=None, supabase_url="https://proyecto.supabase.co", supabase_secret_key="sb_secret_prueba",
                    allowed_origins="https://visor.example", job_runner="local")
app = test_ogc.build_site(settings, FakeGateway(root / "storage"), root)[0]
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning", lifespan="off")
"""


def test_gdal_clients_can_read_both_services(site, tmp_path):
    """RNF-RES-003: un cliente SIG real (GDAL) abre el WFS y el WMS."""
    import pyogrio

    # No todas las compilaciones de GDAL traen estos clientes; sin ellos no hay con qué probar.
    if "WFS" not in pyogrio.list_drivers():
        pytest.skip("Esta compilación de GDAL no incluye el cliente WFS")
    with rasterio.Env() as environment_gdal:
        has_wms = "WMS" in environment_gdal.drivers()

    _, _, (west, south, east, north) = site
    port = free_port()
    root = tmp_path / "servidor"
    root.mkdir()
    tests = Path(__file__).resolve().parent
    environment = os.environ | {"PYTHONPATH": os.pathsep.join([str(tests.parent), str(tests)])}
    server = subprocess.Popen(
        [sys.executable, "-c", SERVER, str(port), str(root), str(tests)], env=environment, cwd=tests.parent
    )
    try:
        for _ in range(300):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                assert server.poll() is None, "el servidor de prueba no arrancó"
                time.sleep(0.1)
        base = f"http://127.0.0.1:{port}/ogc"
        listed = [name for name, _ in pyogrio.list_layers(f"WFS:{base}/wfs")]
        assert [n.split(":")[-1] for n in listed] == ["susceptibilidad", VECTOR]
        frame = pyogrio.read_dataframe(f"WFS:{base}/wfs", layer=listed[0])
        assert sorted(frame["clase"].tolist()) == [1, 5] and frame.geometry.is_valid.all()
        assert frame.total_bounds == pytest.approx([west, south, east, north], abs=2e-4)
        roads = pyogrio.read_dataframe(f"WFS:{base}/wfs", layer=listed[1])
        assert len(roads) == 3 and roads.total_bounds == pytest.approx([-79.658, 0.952, -79.645, 0.965])
        if not has_wms:
            return
        url = (
            f"WMS:{base}/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=susceptibilidad&CRS=CRS:84"
            f"&BBOX={west},{south},{east},{north}&TRANSPARENT=TRUE&FORMAT=image/png"
        )
        with rasterio.open(url) as dataset:
            small = dataset.read(out_shape=(dataset.count, 32, 32))
        assert small[:3, 4, 16].tolist() == CLASS_COLOURS[0].tolist()
    finally:
        server.terminate()
        server.wait(timeout=10)
