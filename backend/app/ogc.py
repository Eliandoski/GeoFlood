"""RIE-SW-002 y RNF-RES-003 · Servicios OGC WMS (1.3.0 y 1.1.1) y WFS 2.0.0 de solo lectura.

Son públicos, como el visor, y entregan únicamente lo publicado: las capas vectoriales publicadas y el
mapa de susceptibilidad publicado. Cada solicitud vuelve a preguntar a la base qué está publicado.

Alcance: GetCapabilities, GetMap, GetFeatureInfo (text/plain y application/json, sin geometría),
DescribeFeatureType y GetFeature. No hay filtros OGC, estilos configurables ni transacciones.
"""

import json
import logging
import math
import threading
from collections import OrderedDict
from datetime import UTC, datetime
from xml.sax.saxutils import escape, quoteattr

from fastapi import APIRouter, Request
from fastapi.responses import Response

log = logging.getLogger("geoflood.ogc")
router = APIRouter()

NAMESPACE = "https://geoflood-esmeraldas.vercel.app/ogc"
MAP_LAYER = "susceptibilidad"
MAP_TITLE = "Susceptibilidad a inundaciones (cinco clases)"
MAX_PIXELS = 2048
MAX_FEATURES = 20_000
CACHED_LAYERS = 4
WGS84 = "urn:ogc:def:crs:EPSG::4326"
CRS84 = "urn:ogc:def:crs:OGC:1.3:CRS84"
# Relleno y borde por categoría, como en el visor.
STYLES = {
    "perimeter": ((11, 93, 82, 30), (11, 93, 82, 255)),
    "flood_inventory": ((217, 58, 43, 120), (158, 31, 20, 255)),
    "waterways": ((191, 221, 242, 140), (20, 71, 110, 255)),
    "road_network": ((74, 74, 74, 0), (74, 74, 74, 255)),
}


class OgcError(Exception):
    def __init__(self, message: str, code: str = "InvalidParameterValue", locator: str = "", status: int = 400):
        super().__init__(message)
        self.message, self.code, self.locator, self.status = message, code, locator, status


# -- Contenido publicado --------------------------------------------------
_geometry_cache: OrderedDict = OrderedDict()
_lock = threading.Lock()


def published(state) -> dict:
    """{nombre: descripción} de lo que hoy está publicado."""
    layers = {}
    mapped = state.gateway.rpc("published_map")
    if mapped:
        layers[MAP_LAYER] = {"kind": "map", "title": MAP_TITLE, "map": mapped, "geometry": "Surface"}
        if mapped.get("accepted") is False:
            layers[MAP_LAYER]["title"] = f"PRELIMINAR (modelo no aceptado) · {MAP_TITLE}"
            layers[MAP_LAYER]["abstract"] = "Modelo no aceptado: resultado preliminar, no usar para decidir."
    for row in state.gateway.rpc("published_layers") or []:
        name = "capa_" + row["version_id"].replace("-", "")
        layers[name] = {
            "kind": "vector",
            "title": f"{row['layer_name']} (versión {row['version_number']})",
            "version_id": row["version_id"],
            "category": row["category"],
            "extent": row.get("extent_wgs84"),
            "abstract": f"Fuente: {row['source_name']}. {row['license_terms']}",
            "geometry": "Geometry",
        }
    return layers


def features(state, layer: dict) -> list:
    """Entidades GeoJSON (longitud, latitud) de una capa publicada. Se guardan las últimas usadas."""
    key = layer["version_id"] if layer["kind"] == "vector" else f"map:{layer['map']['model_id']}"
    with _lock:
        if key in _geometry_cache:
            _geometry_cache.move_to_end(key)
            return _geometry_cache[key]
    if layer["kind"] == "map":
        found = state.model_files.classes_geojson(layer["map"]["model_id"])["features"]
    else:
        found, after = [], -1
        while after is not None and len(found) < MAX_FEATURES:
            page = state.gateway.rpc("published_layer_geojson", {"p_version": layer["version_id"], "p_after": after})
            found += page["features"]
            after = page.get("next")
    with _lock:
        _geometry_cache[key] = found
        while len(_geometry_cache) > CACHED_LAYERS:
            _geometry_cache.popitem(last=False)
    return found


def positions(geometry: dict):
    """Todas las posiciones de una geometría GeoJSON."""
    stack = [geometry["coordinates"]]
    while stack:
        item = stack.pop()
        if item and isinstance(item[0], int | float):
            yield item
        else:
            stack.extend(item)


def bounds_of(found: list) -> tuple | None:
    points = [p for f in found for p in positions(f["geometry"])]
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def extent(layer: dict) -> tuple:
    if layer["kind"] == "map":
        return tuple(layer["map"]["preview_bounds"])
    return tuple(layer.get("extent") or (-79.85, 0.75, -79.45, 1.15))


# -- XML --------------------------------------------------------------------
def xml(body: str, media: str = "text/xml", status: int = 200) -> Response:
    headers = {"Cache-Control": "public, max-age=60"} if status == 200 else {}
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n' + body, status_code=status, media_type=media, headers=headers
    )


def exception_report(error: OgcError, service: str) -> Response:
    locator = f" locator={quoteattr(error.locator)}" if error.locator else ""
    if service == "WMS":
        body = (
            '<ServiceExceptionReport version="1.3.0" xmlns="http://www.opengis.net/ogc">'
            f'<ServiceException code="{error.code}"{locator}>{escape(error.message)}</ServiceException>'
            "</ServiceExceptionReport>"
        )
    else:
        body = (
            '<ows:ExceptionReport version="2.0.0" xmlns:ows="http://www.opengis.net/ows/1.1">'
            f'<ows:Exception exceptionCode="{error.code}"{locator}>'
            f"<ows:ExceptionText>{escape(error.message)}</ows:ExceptionText></ows:Exception></ows:ExceptionReport>"
        )
    return xml(body, status=error.status)


def parameters(request: Request) -> dict:
    # Los nombres de parámetros OGC no distinguen mayúsculas.
    return {key.lower(): value for key, value in request.query_params.items()}


def endpoint(request: Request, path: str) -> str:
    # Tras el proxy del alojamiento, la conexión pública siempre es HTTPS.
    host = request.headers.get("host", "localhost")
    scheme = "http" if host.startswith(("localhost", "127.0.0.1", "testserver")) else "https"
    return f"{scheme}://{host}{path}"


def number_list(text: str, count: int, name: str) -> list:
    try:
        values = [float(v) for v in text.split(",")[:count]]
        if len(values) != count or not all(math.isfinite(v) for v in values):
            raise ValueError
    except ValueError:
        raise OgcError(f"{name} debe tener {count} números separados por comas.", locator=name) from None
    return values


# -- WMS --------------------------------------------------------------------
WMS_CRS = ("CRS:84", "EPSG:4326", "EPSG:3857")


def wms_capabilities(request: Request, layers: dict) -> Response:
    url = quoteattr(endpoint(request, "/ogc/wms?"))
    link = f'<OnlineResource xmlns:xlink="http://www.w3.org/1999/xlink" xlink:type="simple" xlink:href={url}/>'
    entries = []
    for name, layer in layers.items():
        west, south, east, north = extent(layer)
        entries.append(
            f'<Layer queryable="1"><Name>{name}</Name><Title>{escape(layer["title"])}</Title>'
            f"<Abstract>{escape(layer.get('abstract', 'Susceptibilidad relativa; no es una alerta.'))}</Abstract>"
            + "".join(f"<CRS>{c}</CRS>" for c in WMS_CRS)
            + f"<EX_GeographicBoundingBox><westBoundLongitude>{west}</westBoundLongitude>"
            f"<eastBoundLongitude>{east}</eastBoundLongitude><southBoundLatitude>{south}</southBoundLatitude>"
            f"<northBoundLatitude>{north}</northBoundLatitude></EX_GeographicBoundingBox>"
            f'<BoundingBox CRS="CRS:84" minx="{west}" miny="{south}" maxx="{east}" maxy="{north}"/>'
            f'<BoundingBox CRS="EPSG:4326" minx="{south}" miny="{west}" maxx="{north}" maxy="{east}"/></Layer>'
        )
    operation = "<{name}>{formats}<DCPType><HTTP><Get>" + link + "</Get></HTTP></DCPType></{name}>"

    def describe_operation(name: str, *formats: str) -> str:
        return operation.format(name=name, formats="".join(f"<Format>{f}</Format>" for f in formats))

    return xml(
        '<WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">'
        f"<Service><Name>WMS</Name><Title>GeoFlood-AI · Esmeraldas</Title>{link}"
        f"<MaxWidth>{MAX_PIXELS}</MaxWidth><MaxHeight>{MAX_PIXELS}</MaxHeight></Service><Capability><Request>"
        + describe_operation("GetCapabilities", "text/xml")
        + describe_operation("GetMap", "image/png")
        + describe_operation("GetFeatureInfo", *INFO_FORMATS)
        + "</Request><Exception><Format>XML</Format></Exception>"
        "<Layer><Title>Capas publicadas</Title>"
        + "".join(f"<CRS>{c}</CRS>" for c in WMS_CRS)
        + "".join(entries)
        + "</Layer></Capability></WMS_Capabilities>"
    )


def render(state, layers: dict, names: list, crs: str, box: tuple, width: int, height: int, background) -> bytes:
    """PNG RGBA de las capas pedidas, de abajo hacia arriba. `box` en (x, y) del sistema pedido."""
    import numpy as np
    import rasterio
    from rasterio.features import rasterize
    from rasterio.io import MemoryFile
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject, transform_geom
    from shapely.geometry import mapping, shape

    from .geo.variables import CLASS_COLOURS

    target = "EPSG:4326" if crs in ("CRS:84", "EPSG:4326") else crs
    grid = from_bounds(*box, width, height)
    pixel = max((box[2] - box[0]) / width, (box[3] - box[1]) / height)
    image = np.zeros((4, height, width), dtype="float64")
    if background is not None:
        image[:3] = np.asarray(background, dtype="float64")[:, None, None]
        image[3] = 255

    def paint(mask, colour):
        # Composición «encima de» con transparencia.
        alpha = colour[3] / 255
        if not alpha or not mask.any():
            return
        below = image[3][mask] / 255
        total = alpha + below * (1 - alpha)
        for band in range(3):
            image[band][mask] = (colour[band] * alpha + image[band][mask] * below * (1 - alpha)) / total
        image[3][mask] = total * 255

    for name in names:
        layer = layers[name]
        if layer["kind"] == "map":
            asset = state.gateway.select(
                "maps",
                {
                    "model_id": f"eq.{layer['map']['model_id']}",
                    "kind": "eq.classes",
                    "select": "bucket,object_path,sha256",
                },
            )
            if not asset:
                raise OgcError("El mapa publicado no está disponible.", "NoApplicableCode", status=503)
            path = state.model_files.fetch(f"{layer['map']['model_id']}-clases", asset[0])
            classes = np.zeros((height, width), dtype="uint8")
            with rasterio.open(path, driver="GTiff") as source:
                reproject(
                    rasterio.band(source, 1),
                    classes,
                    dst_transform=grid,
                    dst_crs=target,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                )
            for value, colour in enumerate(CLASS_COLOURS, start=1):
                paint(classes == value, (*colour.tolist(), 255))
            continue
        fill, line = STYLES.get(layer["category"], STYLES["perimeter"])
        geometries = [f["geometry"] for f in features(state, layer)]
        if not geometries:
            continue
        if target != "EPSG:4326":
            geometries = transform_geom("EPSG:4326", target, geometries)
        areas, strokes = [], []
        for geometry in geometries:
            item = shape(geometry)
            if item.geom_type.endswith("Polygon"):
                areas.append(mapping(item))
                strokes.append(item.boundary.buffer(0.8 * pixel))
            elif item.geom_type.endswith("Point"):
                strokes.append(item.buffer(4 * pixel))
            else:
                strokes.append(item.buffer(0.8 * pixel))
        for group, colour in ((areas, fill), (strokes, line)):
            shapes = [(g, 1) for g in group if not getattr(g, "is_empty", False)]
            if shapes:
                mask = rasterize(shapes, out_shape=(height, width), transform=grid, fill=0, dtype="uint8")
                paint(mask == 1, colour)

    with MemoryFile() as memory:
        import warnings

        from rasterio.errors import NotGeoreferencedWarning

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with memory.open(driver="PNG", width=width, height=height, count=4, dtype="uint8") as png:
                png.write(image.round().astype("uint8"))
        return memory.read()


def requested_layers(query: dict, layers: dict, key: str = "layers") -> list:
    names = [n for n in query.get(key, "").split(",") if n]
    if not names or len(names) > 8:
        raise OgcError(f"Indica de 1 a 8 capas en {key.upper()}.", "LayerNotDefined", key.upper())
    unknown = [n for n in names if n not in layers]
    if unknown:
        raise OgcError(f"La capa «{unknown[0]}» no está publicada.", "LayerNotDefined", key.upper())
    return names


def map_view(query: dict) -> tuple:
    """(CRS, ancho, alto, rectángulo en (x, y)) de la imagen pedida; sirve a GetMap y a GetFeatureInfo."""
    version = query.get("version", "1.3.0")
    crs = query.get("crs" if version == "1.3.0" else "srs", "").upper()
    if crs not in WMS_CRS:
        raise OgcError(f"Sistema de referencia no admitido. Usa: {', '.join(WMS_CRS)}.", "InvalidCRS", "CRS")
    try:
        width, height = int(query.get("width", "")), int(query.get("height", ""))
    except ValueError:
        raise OgcError("WIDTH y HEIGHT deben ser números enteros.", locator="WIDTH") from None
    if not (1 <= width <= MAX_PIXELS and 1 <= height <= MAX_PIXELS):
        raise OgcError(f"WIDTH y HEIGHT deben estar entre 1 y {MAX_PIXELS}.", locator="WIDTH")
    box = number_list(query.get("bbox", ""), 4, "BBOX")
    # En WMS 1.3.0, EPSG:4326 se escribe latitud, longitud.
    if version == "1.3.0" and crs == "EPSG:4326":
        box = [box[1], box[0], box[3], box[2]]
    if box[0] >= box[2] or box[1] >= box[3]:
        raise OgcError("BBOX está vacío o invertido.", locator="BBOX")
    return crs, width, height, tuple(box)


def get_map(state, layers: dict, query: dict) -> Response:
    names = requested_layers(query, layers)
    if query.get("format", "image/png").lower() != "image/png":
        raise OgcError("Solo se entrega image/png.", "InvalidFormat", "FORMAT")
    crs, width, height, box = map_view(query)
    background = None
    if query.get("transparent", "FALSE").upper() != "TRUE":
        colour = query.get("bgcolor", "0xFFFFFF")
        try:
            value = int(colour.lower().removeprefix("0x"), 16)
        except ValueError:
            raise OgcError("BGCOLOR debe escribirse como 0xRRGGBB.", locator="BGCOLOR") from None
        background = ((value >> 16) & 255, (value >> 8) & 255, value & 255)
    content = render(state, layers, names, crs, box, width, height, background)
    return Response(content, media_type="image/png", headers={"Cache-Control": "public, max-age=60"})


INFO_FORMATS = ("text/plain", "application/json")
MAX_INFO_FEATURES = 20
# Distancia máxima, en píxeles, a la que una línea o un punto cuenta como «bajo el cursor».
INFO_TOLERANCE_PIXELS = 4


def get_feature_info(state, layers: dict, query: dict) -> Response:
    """Entidades de las capas consultadas bajo el píxel (I, J) de una imagen como la de GetMap."""
    from rasterio.warp import transform
    from shapely.geometry import Point, shape

    version = query.get("version", "1.3.0")
    names = requested_layers(query, layers, "query_layers")
    crs, width, height, box = map_view(query)
    info_format = query.get("info_format", "text/plain").lower()
    if info_format not in INFO_FORMATS:
        raise OgcError(f"INFO_FORMAT admitido: {', '.join(INFO_FORMATS)}.", "InvalidFormat", "INFO_FORMAT")
    column_key, row_key = ("i", "j") if version == "1.3.0" else ("x", "y")
    try:
        column, row = int(query.get(column_key, "")), int(query.get(row_key, ""))
    except ValueError:
        raise OgcError(f"{column_key.upper()} y {row_key.upper()} deben ser números enteros.", "InvalidPoint",
                       column_key.upper()) from None  # fmt: skip
    if not (0 <= column < width and 0 <= row < height):
        raise OgcError("El punto consultado queda fuera de la imagen.", "InvalidPoint", column_key.upper())
    try:
        limit = int(query.get("feature_count", "1"))
        if limit < 1:
            raise ValueError
    except ValueError:
        raise OgcError("FEATURE_COUNT debe ser un entero positivo.", locator="FEATURE_COUNT") from None
    limit = min(limit, MAX_INFO_FEATURES)

    step_x, step_y = (box[2] - box[0]) / width, (box[3] - box[1]) / height
    x, y = box[0] + (column + 0.5) * step_x, box[3] - (row + 0.5) * step_y
    if crs == "EPSG:3857":
        lons, lats = transform("EPSG:3857", "EPSG:4326", [x, x + step_x, x], [y, y, y + step_y])
    else:
        lons, lats = [x, x + step_x, x], [y, y, y + step_y]
    point = Point(lons[0], lats[0])
    tolerance = INFO_TOLERANCE_PIXELS * max(abs(lons[1] - lons[0]), abs(lats[2] - lats[0]))

    found = []
    for name in names:
        hits = []
        for number, feature in enumerate(features(state, layers[name]), start=1):
            item = shape(feature["geometry"])
            distance = item.distance(point)
            # Una superficie cuenta solo si contiene el punto; una línea o un punto, si queda cerca.
            if distance <= (0.0 if item.geom_type.endswith("Polygon") else tolerance):
                hits.append((distance, number, feature))
        hits.sort(key=lambda hit: (hit[0], hit[1]))
        found += [(name, number, feature) for _, number, feature in hits[:limit]]
        if len(found) >= limit:
            break
    found = found[:limit]

    headers = {"Cache-Control": "public, max-age=60"}
    if info_format == "application/json":
        body = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": f"{name}.{number}",
                    "geometry": None,
                    "properties": {"capa": name} | feature["properties"],
                }
                for name, number, feature in found
            ],
        }
        return Response(json.dumps(body), media_type="application/json", headers=headers)
    if not found:
        text = "Sin entidades publicadas en el punto consultado.\n"
    else:
        text = "".join(
            f"Capa: {name}\n"
            + "".join(f"  {key}: {value}\n" for key, value in feature["properties"].items() if value is not None)
            for name, _, feature in found
        )
    return Response(text, media_type="text/plain; charset=utf-8", headers=headers)


@router.get("/ogc/wms")
def wms(request: Request):
    query = parameters(request)
    try:
        if query.get("service", "WMS").upper() != "WMS":
            raise OgcError("SERVICE debe ser WMS.", locator="SERVICE")
        operation = query.get("request", "").lower()
        if operation == "getcapabilities":
            return wms_capabilities(request, published(request.app.state))
        if operation == "getmap":
            return get_map(request.app.state, published(request.app.state), query)
        if operation == "getfeatureinfo":
            return get_feature_info(request.app.state, published(request.app.state), query)
        raise OgcError("Operación no admitida.", "OperationNotSupported", "REQUEST")
    except OgcError as error:
        return exception_report(error, "WMS")


# -- WFS --------------------------------------------------------------------
def wfs_capabilities(request: Request, layers: dict) -> Response:
    url = quoteattr(endpoint(request, "/ogc/wfs?"))
    operations = "".join(
        f'<ows:Operation name="{name}"><ows:DCP><ows:HTTP><ows:Get xlink:href={url}/></ows:HTTP></ows:DCP>'
        "</ows:Operation>"
        for name in ("GetCapabilities", "DescribeFeatureType", "GetFeature")
    )
    types = "".join(
        f"<FeatureType><Name>gf:{name}</Name><Title>{escape(layer['title'])}</Title>"
        f"<DefaultCRS>{WGS84}</DefaultCRS><OtherCRS>{CRS84}</OtherCRS><ows:WGS84BoundingBox>"
        f"<ows:LowerCorner>{extent(layer)[0]} {extent(layer)[1]}</ows:LowerCorner>"
        f"<ows:UpperCorner>{extent(layer)[2]} {extent(layer)[3]}</ows:UpperCorner>"
        "</ows:WGS84BoundingBox></FeatureType>"
        for name, layer in layers.items()
    )
    conformance = "".join(
        f'<ows:Constraint name="{name}"><ows:NoValues/><ows:DefaultValue>{value}</ows:DefaultValue></ows:Constraint>'
        for name, value in (
            ("ImplementsSimpleWFS", "TRUE"),
            ("ImplementsBasicWFS", "FALSE"),
            ("KVPEncoding", "TRUE"),
            ("ImplementsResultPaging", "TRUE"),
        )
    )
    return xml(
        '<wfs:WFS_Capabilities version="2.0.0" xmlns="http://www.opengis.net/wfs/2.0" '
        'xmlns:wfs="http://www.opengis.net/wfs/2.0" xmlns:ows="http://www.opengis.net/ows/1.1" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:gf="{NAMESPACE}">'
        "<ows:ServiceIdentification><ows:Title>GeoFlood-AI · Esmeraldas</ows:Title>"
        "<ows:ServiceType>WFS</ows:ServiceType><ows:ServiceTypeVersion>2.0.0</ows:ServiceTypeVersion>"
        "</ows:ServiceIdentification><ows:OperationsMetadata>"
        + operations
        + conformance
        + "</ows:OperationsMetadata><FeatureTypeList>"
        + types
        + "</FeatureTypeList></wfs:WFS_Capabilities>"
    )


def properties_of(layer: dict) -> dict:
    if layer["kind"] == "map":
        return {
            "clase": "int",
            "nombre": "string",
            "probabilidad_desde": "double",
            "probabilidad_hasta": "double",
            "area_m2": "double",
        }
    return {"index": "int"}


def selected_types(query: dict, layers: dict, required: bool) -> list:
    text = query.get("typenames") or query.get("typename") or ""
    names = [n.split(":")[-1] for n in text.split(",") if n]
    if not names:
        if required:
            raise OgcError("Indica TYPENAMES.", "MissingParameterValue", "typeNames")
        return list(layers)
    for name in names:
        if name not in layers:
            raise OgcError(f"La capa «{name}» no está publicada.", locator="typeNames")
    return names


def describe(layers: dict, names: list) -> Response:
    kinds = {"int": "xsd:int", "string": "xsd:string", "double": "xsd:double"}
    parts = []
    for name in names:
        surface = layers[name]["geometry"] == "Surface"
        geometry = "gml:SurfacePropertyType" if surface else "gml:GeometryPropertyType"
        fields = "".join(
            f'<xsd:element name="{field}" type="{kinds[kind]}" minOccurs="0"/>'
            for field, kind in properties_of(layers[name]).items()
        )
        parts.append(
            f'<xsd:element name="{name}" type="gf:{name}Type" substitutionGroup="gml:AbstractFeature"/>'
            f'<xsd:complexType name="{name}Type"><xsd:complexContent>'
            '<xsd:extension base="gml:AbstractFeatureType"><xsd:sequence>'
            f'<xsd:element name="geometry" type="{geometry}"/>{fields}'
            "</xsd:sequence></xsd:extension></xsd:complexContent></xsd:complexType>"
        )
    return xml(
        f'<xsd:schema xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:gml="http://www.opengis.net/gml/3.2" '
        f'xmlns:gf="{NAMESPACE}" targetNamespace="{NAMESPACE}" elementFormDefault="qualified">'
        '<xsd:import namespace="http://www.opengis.net/gml/3.2" '
        'schemaLocation="http://schemas.opengis.net/gml/3.2.1/gml.xsd"/>' + "".join(parts) + "</xsd:schema>",
        "application/gml+xml; version=3.2",
    )


def gml_geometry(geometry: dict, identifier: str, srs: str | None) -> str:
    kind, coordinates = geometry["type"], geometry["coordinates"]
    swap = srs == WGS84

    def text(points):
        return " ".join(f"{p[1]} {p[0]}" if swap else f"{p[0]} {p[1]}" for p in points)

    attributes = f' gml:id="{identifier}"' + (f' srsName="{srs}"' if srs else "")
    if kind == "Point":
        return f"<gml:Point{attributes}><gml:pos>{text([coordinates])}</gml:pos></gml:Point>"
    if kind == "LineString":
        return f"<gml:LineString{attributes}><gml:posList>{text(coordinates)}</gml:posList></gml:LineString>"
    if kind == "Polygon":
        rings = "".join(
            f"<gml:{side}><gml:LinearRing><gml:posList>{text(ring)}</gml:posList></gml:LinearRing></gml:{side}>"
            for side, ring in zip(["exterior"] + ["interior"] * (len(coordinates) - 1), coordinates, strict=True)
        )
        return f"<gml:Polygon{attributes}>{rings}</gml:Polygon>"
    single = {"MultiPoint": ("MultiPoint", "pointMember", "Point"),
              "MultiLineString": ("MultiCurve", "curveMember", "LineString"),
              "MultiPolygon": ("MultiSurface", "surfaceMember", "Polygon")}.get(kind)  # fmt: skip
    if not single:
        raise OgcError("Hay un tipo de geometría no admitido.", "NoApplicableCode", status=500)
    container, member, part = single
    inner = "".join(
        f"<gml:{member}>{gml_geometry({'type': part, 'coordinates': c}, f'{identifier}.{i}', srs)}</gml:{member}>"
        for i, c in enumerate(coordinates)
    )
    return f"<gml:{container}{attributes}>{inner}</gml:{container}>"


def get_feature(request: Request, layers: dict, query: dict) -> Response:
    names = selected_types(query, layers, required=True)
    if len(names) != 1:
        raise OgcError("Pide una capa por solicitud.", locator="typeNames")
    name, layer = names[0], layers[names[0]]
    output = query.get("outputformat", "application/gml+xml; version=3.2").lower().replace("+xml ", "+xml;")
    as_json = "json" in output
    if not as_json and "gml" not in output and output not in ("xmlschema", "text/xml"):
        raise OgcError("Formato de salida no admitido: GML 3.2 o GeoJSON.", locator="outputFormat")
    srs = query.get("srsname", CRS84 if as_json else WGS84)
    latitude_first = srs.upper() in (WGS84.upper(), "HTTP://WWW.OPENGIS.NET/DEF/CRS/EPSG/0/4326", "EPSG:4326")
    if not latitude_first and "CRS84" not in srs.upper():
        raise OgcError("Solo se entrega en WGS 84 (EPSG:4326 o CRS84).", locator="srsName")
    srs = WGS84 if latitude_first else CRS84

    found = list(enumerate(features(request.app.state, layer), start=1))
    if "bbox" in query:
        values = query["bbox"].split(",")
        box = number_list(query["bbox"], 4, "bbox")
        # El rectángulo usa el orden de ejes de su sistema; sin indicarlo, el de srsName y, si falta,
        # el sistema por defecto de las capas (latitud, longitud).
        box_crs = values[4] if len(values) > 4 else query.get("srsname", WGS84)
        if "CRS84" not in box_crs.upper():
            box = [box[1], box[0], box[3], box[2]]

        def touches(feature):
            b = bounds_of([feature])
            return b[0] <= box[2] and b[2] >= box[0] and b[1] <= box[3] and b[3] >= box[1]

        found = [item for item in found if touches(item[1])]
    matched = len(found)
    try:
        start = int(query.get("startindex", "0"))
        count = int(query.get("count") or query.get("maxfeatures") or MAX_FEATURES)
        if start < 0 or count < 0:
            raise ValueError
    except ValueError:
        raise OgcError("startIndex y count deben ser enteros no negativos.", locator="count") from None
    page = [] if query.get("resulttype", "").lower() == "hits" else found[start : start + min(count, MAX_FEATURES)]
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    if as_json:
        body = {
            "type": "FeatureCollection",
            "numberMatched": matched,
            "numberReturned": len(page),
            "timeStamp": stamp,
            "features": [
                {
                    "type": "Feature",
                    "id": f"{name}.{number}",
                    "geometry": f["geometry"],
                    "properties": f["properties"],
                }
                for number, f in page
            ],
        }
        return Response(json.dumps(body), media_type="application/geo+json")

    members = []
    for number, feature in page:
        identifier = f"{name}.{number}"
        values = "".join(
            f"<gf:{field}>{escape(str(feature['properties'][field]))}</gf:{field}>"
            for field in properties_of(layer)
            if feature["properties"].get(field) is not None
        )
        shape = gml_geometry(feature["geometry"], identifier + ".g", srs)
        members.append(
            f'<wfs:member><gf:{name} gml:id="{identifier}"><gf:geometry>{shape}</gf:geometry>'
            f"{values}</gf:{name}></wfs:member>"
        )
    schema = endpoint(request, f"/ogc/wfs?service=WFS&version=2.0.0&request=DescribeFeatureType&typeNames=gf:{name}")
    return xml(
        '<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" xmlns:gml="http://www.opengis.net/gml/3.2" '
        f'xmlns:gf="{NAMESPACE}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        f"xsi:schemaLocation={quoteattr(f'{NAMESPACE} {schema}')} "
        f'timeStamp="{stamp}" numberMatched="{matched}" numberReturned="{len(page)}">'
        + "".join(members)
        + "</wfs:FeatureCollection>",
        "application/gml+xml; version=3.2",
    )


@router.get("/ogc/wfs")
def wfs(request: Request):
    query = parameters(request)
    try:
        if query.get("service", "").upper() != "WFS":
            raise OgcError("SERVICE debe ser WFS.", "MissingParameterValue", "service")
        operation = query.get("request", "").lower()
        if operation not in ("getcapabilities", "describefeaturetype", "getfeature"):
            raise OgcError("Operación no admitida.", "OperationNotSupported", "request")
        layers = published(request.app.state)
        if operation == "getcapabilities":
            return wfs_capabilities(request, layers)
        if operation == "describefeaturetype":
            return describe(layers, selected_types(query, layers, required=False))
        return get_feature(request, layers, query)
    except OgcError as error:
        return exception_report(error, "WFS")
