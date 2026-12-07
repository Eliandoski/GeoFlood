"""Descarga la ventana del modelo de tres imágenes Sentinel-1 RTC (VV) de Microsoft Planetary Computer.

Declarado en docs/mejora-del-modelo.md (sección 10). Sin cuenta: el servicio entrega un token público de lectura (se pasa como argumento).
Uso: python descargar_sentinel1.py <carpeta del modelo> <carpeta de salida> <token>
El token se pide con: curl https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel1euwestrtc/sentinel1-grd-rtc
"""

import sys
from pathlib import Path

import rasterio
from pyproj import Transformer
from rasterio.windows import from_bounds

BASE = "https://sentinel1euwestrtc.blob.core.windows.net/sentinel1-grd-rtc/GRD"

SCENES = {
    "antes_20261117": f"{BASE}/2026/11/17/IW/DV/S1D_IW_GRDH_1SDV_20261117T110005_20261117T110034_005506_00A870_B518",
    "antes_20261123": f"{BASE}/2026/11/23/IW/DV/S1C_IW_GRDH_1SDV_20261123T105943_20261123T110008_010463_014E99_6808",
    "durante_20261205": f"{BASE}/2026/12/5/IW/DV/S1C_IW_GRDH_1SDV_20261205T105942_20261205T110007_010638_015467_B534",
}


def main(model: str, out: str, token: str) -> None:
    target = rasterio.open(Path(model) / "probabilidad.tif")
    west, south, east, north = target.bounds
    Path(out).mkdir(parents=True, exist_ok=True)
    for name, root in SCENES.items():
        with rasterio.open(f"{root}/measurement/iw-vv.rtc.tiff?{token}") as src:
            box = Transformer.from_crs(
                target.crs, src.crs, always_xy=True
            ).transform_bounds(west - 500, south - 500, east + 500, north + 500)
            window = (
                from_bounds(*box, transform=src.transform)
                .round_offsets()
                .round_lengths()
            )
            data = src.read(1, window=window)
            profile = src.profile | {
                "height": data.shape[0],
                "width": data.shape[1],
                "transform": src.window_transform(window),
                "compress": "deflate",
            }
            with rasterio.open(Path(out) / f"{name}_vv.tif", "w", **profile) as dst:
                dst.write(data, 1)
            print(name, src.crs, data.shape, data.dtype, float((data > 0).mean()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
