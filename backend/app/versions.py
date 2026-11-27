"""Versiones nativas de GDAL, PROJ y GEOS.

Las fijan los paquetes (wheels manylinux) declarados en requirements.txt. El build de Docker
ejecuta `python -m app.versions --check` y falla si alguna cambia.
"""

import sys

EXPECTED_IN_CONTAINER = {
    "rasterio": "1.5.2",
    "rasterio_gdal": "3.12.2",
    "rasterio_proj": "9.8.1",
    "pyogrio_gdal": "3.12.4",
    "pyproj_proj": "9.8.1",
    "geos": "3.14.1",
}


def native_versions() -> dict:
    import pyogrio
    import pyproj
    import rasterio
    import shapely

    return {
        "rasterio": rasterio.__version__,
        "rasterio_gdal": rasterio.__gdal_version__,
        "rasterio_proj": rasterio.__proj_version__,
        "pyogrio_gdal": pyogrio.__gdal_version_string__,
        "pyproj_proj": pyproj.proj_version_str,
        "geos": shapely.geos_version_string,
    }


def main(argv: list[str]) -> int:
    found = native_versions()
    print(found)
    if "--check" in argv:
        differences = {k: (v, found.get(k)) for k, v in EXPECTED_IN_CONTAINER.items() if found.get(k) != v}
        if differences:
            print(f"Versiones distintas a las fijadas (esperada, encontrada): {differences}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
