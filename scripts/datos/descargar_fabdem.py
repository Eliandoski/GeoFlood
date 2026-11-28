"""Descarga las teselas de FABDEM V1-2 que cubren un rectángulo, sin bajar los paquetes completos.

FABDEM: Hawker y otros (2022), Universidad de Bristol. Licencia CC BY-NC-SA 4.0 (uso no comercial).
Cada paquete de 10° pesa varios cientos de MB o más; se leen del ZIP remoto solo las teselas de 1° necesarias.

Uso: descargar_fabdem.py <carpeta_salida> <oeste> <sur> <este> <norte>     (grados, WGS 84)
"""

import hashlib
import io
import math
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn"
AGENT = {"User-Agent": "geoflood-data-fetch/1.0"}
BLOCK = 1 << 20


def request(url: str, **headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT | headers), timeout=120)


class RemoteFile(io.RawIOBase):
    """Archivo remoto de solo lectura, por rangos HTTP, con una caché de bloques."""

    def __init__(self, url: str):
        self.url, self.position, self.blocks = url, 0, {}
        with request(url, Range="bytes=0-0") as response:
            if response.status != 206:
                raise OSError("El servidor no admite lectura por rangos.")
            self.size = int(response.headers["Content-Range"].rsplit("/", 1)[1])

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.position = offset + (0, self.position, self.size)[whence]
        return self.position

    def tell(self):
        return self.position

    def block(self, index: int) -> bytes:
        if index not in self.blocks:
            first = index * BLOCK
            last = min(first + BLOCK, self.size) - 1
            for attempt in range(3):
                try:
                    with request(self.url, Range=f"bytes={first}-{last}") as response:
                        data = response.read()
                    if len(data) == last - first + 1:
                        break
                except OSError:
                    if attempt == 2:
                        raise
            else:
                raise OSError("Respuesta incompleta del servidor.")
            self.blocks[index] = data
        return self.blocks[index]

    def readinto(self, buffer):
        wanted = min(len(buffer), self.size - self.position)
        done = 0
        while done < wanted:
            index, offset = divmod(self.position, BLOCK)
            piece = self.block(index)[offset : offset + wanted - done]
            buffer[done : done + len(piece)] = piece
            done += len(piece)
            self.position += len(piece)
        return done


def corner(lat: int, lon: int) -> str:
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"


def main() -> None:
    out = Path(sys.argv[1])
    west, south, east, north = (float(v) for v in sys.argv[2:6])
    out.mkdir(parents=True, exist_ok=True)
    packages: dict[str, list[str]] = {}
    for lat in range(math.floor(south), math.floor(north) + 1):
        for lon in range(math.floor(west), math.floor(east) + 1):
            low_lat, low_lon = lat // 10 * 10, lon // 10 * 10
            package = f"{corner(low_lat, low_lon)}-{corner(low_lat + 10, low_lon + 10)}_FABDEM_V1-2.zip"
            packages.setdefault(package, []).append(f"{corner(lat, lon)}_FABDEM_V1-2.tif")
    for package, tiles in packages.items():
        with zipfile.ZipFile(io.BufferedReader(RemoteFile(f"{BASE}/{package}"), BLOCK)) as archive:
            names = {Path(n).name: n for n in archive.namelist()}
            for tile in tiles:
                if tile not in names:
                    print(f"{tile}: no está en {package} (sin tierra en esa tesela)")
                    continue
                data = archive.read(names[tile])  # zipfile comprueba el CRC
                (out / tile).write_bytes(data)
                print(f"{tile}: {len(data):,} bytes · sha256 {hashlib.sha256(data).hexdigest()}")
    with request(f"{BASE}/license.txt") as response:
        (out / "license.txt").write_bytes(response.read())


if __name__ == "__main__":
    main()
