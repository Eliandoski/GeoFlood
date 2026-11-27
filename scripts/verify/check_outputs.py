"""Comprueba sobre archivos reales descargados de Storage que la alineación conserva NoData.

python scripts/verify/check_outputs.py scripts/verify/salida
"""

import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject


def main(folder: str) -> int:
    original = Path(folder) / "elevacion_original.tif"
    normalized = Path(folder) / "elevacion_normalizada.tif"
    with rasterio.open(original) as src, rasterio.open(normalized) as out:
        assert out.crs.to_epsg() == 32617, out.crs
        assert out.res == (12.5, 12.5), out.res
        assert out.transform.c % 12.5 == 0 and out.transform.f % 12.5 == 0, "origen no alineado a 12,5 m"
        assert out.nodata == -9999.0, out.nodata
        data = src.read(1)
        valid_source = data != src.nodata
        result = out.read(1)
        valid = result != out.nodata
        # Traslado independiente de la validez: 1 con dato, 2 sin dato, 0 fuera del archivo.
        expected = np.zeros(out.shape, dtype="uint8")
        reproject(
            np.where(valid_source, 1, 2).astype("uint8"),
            expected,
            src_transform=src.transform,
            src_crs=src.crs,
            dst_transform=out.transform,
            dst_crs=out.crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
        filled = int((valid & (expected != 1)).sum())
        assert filled == 0, f"{filled} celdas sin dato fueron rellenadas"
        assert (expected == 2).sum() > 0, "la muestra debe tener un hueco"
        low, high = float(data[valid_source].min()), float(data[valid_source].max())
        assert result[valid].min() >= low - 1e-3 and result[valid].max() <= high + 1e-3, "valores fuera de rango"
        print(f"Rejilla {out.width}×{out.height} · celdas con dato {int(valid.sum())} · NoData {int((~valid).sum())}")
        print(f"Celdas sobre el hueco original: {int((expected == 2).sum())}, todas NoData")
        print(f"Rango original {low:.2f}–{high:.2f}; normalizado {result[valid].min():.2f}–{result[valid].max():.2f}")
    print("OK: NoData conservado y cuadrícula de 12,5 m correcta")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "scripts/verify/salida"))
