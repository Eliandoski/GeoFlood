"""Extrae el Cuadro 15 (coordenadas del suelo urbano, PUGS 2024) del PDF de la ordenanza municipal.

Lee las celdas de la tabla de las páginas 527-534 del PDF, comprueba la numeración y los vértices
repetidos, y escribe `vertices_limite_urbano.csv`. No interpreta el sistema de coordenadas ni
construye polígonos. Requiere `pdfplumber`. Desde la raíz del repositorio:

    python scripts/datos/extraer_limite_urbano.py RUTA_AL_PDF datos/limite_urbano
"""

import csv
import hashlib
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pdfplumber

PAGES = range(527, 535)  # numeradas 67-74 en el PUGS
NUMBER = re.compile(r"^\d+(,\d+)?$")


def read_vertices(pdf_path):
    """Devuelve (filas, problemas). Cada fila: punto, este, norte (texto con punto decimal), página."""
    rows, problems = [], []
    with pdfplumber.open(pdf_path) as pdf:
        for page_number in PAGES:
            tables = pdf.pages[page_number - 1].find_tables()
            if len(tables) != 1:
                problems.append(f"página {page_number}: {len(tables)} tablas")
            for table in tables:
                for line in table.extract():
                    cells = [c.strip() for c in line if c and c.strip()]
                    if not cells or cells == ["PUNTO", "ESTE", "NORTE"] * (len(cells) // 3):
                        continue
                    if len(cells) % 3:
                        problems.append(f"página {page_number}: fila incompleta {cells}")
                        continue
                    for i in range(0, len(cells), 3):
                        point, east, north = cells[i : i + 3]
                        if not (point.isdigit() and NUMBER.match(east) and NUMBER.match(north)):
                            problems.append(f"página {page_number}: valor no numérico {cells[i : i + 3]}")
                            continue
                        rows.append((int(point), east.replace(",", "."), north.replace(",", "."), page_number))
    rows.sort(key=lambda r: r[0])
    return rows, problems


def repeated_points(rows):
    """Grupos de números de punto que comparten exactamente la misma coordenada."""
    groups = defaultdict(list)
    for point, east, north, _ in rows:
        groups[(Decimal(east), Decimal(north))].append(point)
    return sorted((v for v in groups.values() if len(v) > 1), key=lambda v: v[0])


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows, problems = read_vertices(source)
    numbers = [r[0] for r in rows]
    missing = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
    duplicated = sorted({n for n in numbers if numbers.count(n) > 1})

    out.mkdir(parents=True, exist_ok=True)
    with open(out / "vertices_limite_urbano.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["punto", "este", "norte", "pagina_pdf"])
        writer.writerows(rows)

    print("PDF sha256:", hashlib.sha256(source.read_bytes()).hexdigest())
    print("filas:", len(rows), "· puntos:", min(numbers), "a", max(numbers))
    print("faltan:", missing or "ninguno", "· números repetidos:", duplicated or "ninguno")
    for page in PAGES:
        found = [r[0] for r in rows if r[3] == page]
        print(f"  página {page}: {len(found)} filas ({min(found)}-{max(found)})")
    print("sin decimales en este y norte:", sum("." not in r[1] and "." not in r[2] for r in rows))
    print("coordenadas repetidas:", repeated_points(rows))
    print("problemas:", problems or "ninguno")


if __name__ == "__main__":
    main()
