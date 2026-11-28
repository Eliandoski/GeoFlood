"""RNF-BDD-004 · Respaldo y restauración de la base y de los archivos de GeoFlood-AI.

Solo usa la biblioteca estándar de Python. Variables de entorno: SUPABASE_URL y SUPABASE_SECRET_KEY
(la clave secreta nunca se escribe en disco).

    python respaldo.py crear CARPETA        descarga tablas y archivos y escribe el manifiesto
    python respaldo.py verificar CARPETA    comprueba que el respaldo está completo y sin alteraciones
    python respaldo.py ensayo CARPETA       escribe ensayo_restauracion.sql (restaura y compara en una
                                            transacción que se revierte, sobre el proyecto de origen)
    python respaldo.py restaurar CARPETA    escribe restaurar.sql para un proyecto NUEVO con las
                                            migraciones aplicadas y sin datos
    python respaldo.py subir CARPETA        sube los archivos al proyecto indicado por las variables

No incluye las cuentas de Supabase Auth (correos y contraseñas): se vuelven a crear. Los nombres y roles
se restauran solo para las cuentas que ya existan con el mismo identificador.
"""

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

BUCKET = "geodata"
PAGE = 1000
# Tabla → columnas de orden (clave primaria). Nombres de las columnas geométricas que viajan como texto.
TABLES = {
    "roles": "code",
    "permissions": "code",
    "role_permissions": "role_code,permission_code",
    "profiles": "user_id",
    "user_roles": "user_id,role_code",
    "audit_log": "id",
    "data_sources": "id",
    "layers": "id",
    "layer_versions": "id",
    "grids": "id",
    "layer_assets": "id",
    "layer_features": "id",
    "import_jobs": "id",
    "analysis_runs": "id",
    "run_inputs": "run_id,role",
    "run_variables": "id",
    "models": "id",
    "model_inputs": "model_id,role",
    "model_variables": "model_id,code",
    "model_metrics": "id",
    "model_assets": "id",
    "maps": "id",
    "model_shap": "model_id,code",
    "incidents": "id",
}
GEOMETRY = {"layer_versions": "footprint", "layer_features": "geom"}
# Tablas que crean las propias migraciones: en una restauración no se duplican.
SEEDED = ("roles", "permissions", "role_permissions")
# Solo para cuentas que existan en el proyecto de destino.
ACCOUNT_TABLES = ("profiles", "user_roles")
# Archivos registrados en la base: (tabla, columna con la ruta, columna con su SHA-256).
FILES = (
    ("layer_assets", "object_path", "sha256"),
    ("run_variables", "object_path", "sha256"),
    ("run_variables", "preview_path", None),
    ("model_assets", "object_path", "sha256"),
    ("maps", "object_path", "sha256"),
    ("maps", "preview_path", None),
)


class Supabase:
    def __init__(self):
        self.url = os.environ["SUPABASE_URL"].rstrip("/")
        self.key = os.environ["SUPABASE_SECRET_KEY"]

    def request(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
        headers = {"apikey": self.key, "User-Agent": "geoflood-backup/1.0"} | (headers or {})
        if not self.key.startswith("sb_"):
            headers["Authorization"] = f"Bearer {self.key}"
        for attempt in range(4):
            try:
                request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
                with urllib.request.urlopen(request, timeout=120) as response:
                    return response.read()
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == 3:
                    raise SystemExit(f"{method} {path.split('?')[0]} → HTTP {error.code}: {error.read()[:300]}") from None
            except urllib.error.URLError as error:
                if attempt == 3:
                    raise SystemExit(f"No se pudo contactar el proyecto: {error.reason}") from None
            time.sleep(5 * (attempt + 1))
        raise AssertionError("sin respuesta")

    def rows(self, table: str, order: str) -> list:
        select = "*"
        if table in GEOMETRY:
            # La geometría viaja como EWKB en texto: sin pérdida de precisión.
            columns = json.loads(self.request("GET", "/rest/v1/", headers={"Accept": "application/openapi+json"}))
            names = columns["definitions"][table]["properties"]
            select = ",".join(f"{c}::text" if c == GEOMETRY[table] else c for c in names)
        found = []
        while True:
            query = urllib.parse.urlencode({"select": select, "order": order, "limit": PAGE, "offset": len(found)})
            page = json.loads(self.request("GET", f"/rest/v1/{table}?{query}"))
            found += page
            if len(page) < PAGE:
                return found


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def referenced_files(tables: dict) -> dict:
    files: dict = {}
    for table, column, sha in FILES:
        for row in tables[table]:
            if row.get(column):
                files[row[column]] = (row[sha] if sha else None) or files.get(row[column])
    return files


def read_backup(folder: Path):
    manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
    tables = {name: json.loads((folder / "tablas" / f"{name}.json").read_text(encoding="utf-8")) for name in TABLES}
    return manifest, tables


def create(folder: Path) -> None:
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit("La carpeta ya tiene contenido: usa una nueva.")
    client = Supabase()
    (folder / "tablas").mkdir(parents=True, exist_ok=True)
    manifest = {"creado": datetime.now(UTC).isoformat(), "proyecto": client.url, "tablas": {}, "archivos": {}}
    tables = {}
    for name, order in TABLES.items():
        tables[name] = client.rows(name, order)
        content = json.dumps(tables[name], ensure_ascii=False).encode("utf-8")
        (folder / "tablas" / f"{name}.json").write_bytes(content)
        manifest["tablas"][name] = {"filas": len(tables[name]), "sha256": digest(content)}
    for path, expected in sorted(referenced_files(tables).items()):
        content = client.request("GET", f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(path)}")
        if expected and digest(content) != expected:
            raise SystemExit(f"El archivo {path} no coincide con el SHA-256 registrado en la base.")
        target = folder / "archivos" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        manifest["archivos"][path] = {"bytes": len(content), "sha256": digest(content)}
    (folder / "manifiesto.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    size = sum(f["bytes"] for f in manifest["archivos"].values())
    rows = sum(t["filas"] for t in manifest["tablas"].values())
    print(f"Respaldo creado: {len(TABLES)} tablas con {rows} filas y {len(manifest['archivos'])} archivos "
          f"({size / 1048576:.1f} MB).")


def verify(folder: Path) -> None:
    manifest, tables = read_backup(folder)
    problems = []
    for name, expected in manifest["tablas"].items():
        content = (folder / "tablas" / f"{name}.json").read_bytes()
        if digest(content) != expected["sha256"] or len(tables[name]) != expected["filas"]:
            problems.append(f"la tabla {name} cambió")
    for path, expected in manifest["archivos"].items():
        target = folder / "archivos" / path
        if not target.is_file() or digest(target.read_bytes()) != expected["sha256"]:
            problems.append(f"falta o cambió el archivo {path}")
    for path, expected in referenced_files(tables).items():
        entry = manifest["archivos"].get(path)
        if not entry or (expected and entry["sha256"] != expected):
            problems.append(f"la base referencia {path} y el respaldo no lo tiene igual")
    if problems:
        raise SystemExit("Respaldo NO válido:\n- " + "\n- ".join(problems[:20]))
    print(f"Respaldo íntegro: {len(manifest['tablas'])} tablas y {len(manifest['archivos'])} archivos.")


def literal(rows: list) -> str:
    text = json.dumps(rows, ensure_ascii=False)
    if "$respaldo$" in text:
        raise SystemExit("Los datos contienen el delimitador reservado.")
    return f"$respaldo${text}$respaldo$::jsonb"


def load_sql(schema: str, tables: dict, rehearsal: bool) -> str:
    """Carga las filas sin claves foráneas y las vuelve a crear después, lo que valida todas las relaciones."""
    parts = [f"""
create temporary table claves on commit drop as
  select c.conrelid::regclass::text as tabla, c.conname, pg_get_constraintdef(c.oid) as definicion
  from pg_constraint c join pg_class t on t.oid = c.conrelid join pg_namespace n on n.oid = t.relnamespace
  where c.contype = 'f' and n.nspname = '{schema}';
do $$ declare k record; begin
  for k in select * from claves loop execute format('alter table %s drop constraint %I', k.tabla, k.conname); end loop;
end $$;"""]
    for name in TABLES:
        rows = tables[name]
        if not rows or (rehearsal is False and name in SEEDED):
            continue
        source = f"jsonb_populate_recordset(null::{schema}.{name}, {literal(rows)}) as r"
        condition = " where exists (select 1 from auth.users u where u.id = r.user_id)" if name in ACCOUNT_TABLES else ""
        parts.append(f"insert into {schema}.{name} overriding system value select r.* from {source}{condition};")
    parts.append("""
do $$ declare k record; begin
  for k in select * from claves loop execute format('alter table %s add constraint %I %s', k.tabla, k.conname, k.definicion); end loop;
end $$;""")
    return "\n".join(parts)


def rehearsal_sql(tables: dict) -> str:
    schema = "restauracion_prueba"
    names = list(TABLES)
    create_tables = "\n".join(
        f"create table {schema}.{name} (like public.{name} including all);" for name in names
    )
    # Las claves se copian de las tablas reales, apuntando al esquema de prueba.
    copy_keys = f"""
set local search_path = '';
do $$ declare k record; begin
  for k in select t.relname, c.conname, pg_get_constraintdef(c.oid) as definicion
    from pg_constraint c join pg_class t on t.oid = c.conrelid join pg_namespace n on n.oid = t.relnamespace
    where c.contype = 'f' and n.nspname = 'public' and t.relname = any (array[{", ".join(f"'{n}'" for n in names)}])
  loop
    execute format('alter table {schema}.%I add constraint %I %s', k.relname, k.conname,
      replace(k.definicion, 'REFERENCES public.', 'REFERENCES {schema}.'));
  end loop;
end $$;
set local search_path = public, extensions;"""
    comparisons = "\nunion all\n".join(
        f"""select '{name}' as tabla, a.n as originales, b.n as restauradas, a.h = b.h as identicas
from (select count(*) n, md5(coalesce(string_agg(md5(to_jsonb(x)::text), '' order by md5(to_jsonb(x)::text)), '')) h from public.{name} x) a,
     (select count(*) n, md5(coalesce(string_agg(md5(to_jsonb(x)::text), '' order by md5(to_jsonb(x)::text)), '')) h from {schema}.{name} x) b"""
        for name in names
    )
    return (
        f"begin;\ncreate schema {schema};\n{create_tables}\n{copy_keys}\n{load_sql(schema, tables, True)}\n"
        f"""create temporary table comparacion on commit drop as
{comparisons};
select count(*) as tablas, sum(originales) as filas_originales, sum(restauradas) as filas_restauradas,
  coalesce(string_agg(tabla, ', ') filter (where not identicas or originales <> restauradas), 'ninguna') as con_diferencias
from comparacion;
rollback;
"""
    )


def restore_sql(tables: dict) -> str:
    guard = " + ".join(f"(select count(*) from public.{n})" for n in TABLES if n not in SEEDED + ACCOUNT_TABLES
                       and n != "audit_log")
    sequences = """
select setval(pg_get_serial_sequence('public.audit_log', 'id'), greatest((select max(id) from public.audit_log), 1));
select setval(pg_get_serial_sequence('public.layer_features', 'id'), greatest((select max(id) from public.layer_features), 1));
select setval(pg_get_serial_sequence('public.model_metrics', 'id'), greatest((select max(id) from public.model_metrics), 1));
select setval('public.models_number_seq', greatest((select max(number) from public.models), 1));"""
    return f"""-- Restauración en un proyecto NUEVO con las migraciones aplicadas.
begin;
do $$ begin
  if {guard} > 0 then raise exception 'El proyecto de destino ya tiene datos: no se restaura encima'; end if;
end $$;
delete from public.audit_log;
{load_sql('public', tables, False)}
{sequences}
commit;
"""


def upload(folder: Path) -> None:
    manifest, _ = read_backup(folder)
    client = Supabase()
    for number, (path, entry) in enumerate(sorted(manifest["archivos"].items()), start=1):
        content = (folder / "archivos" / path).read_bytes()
        if digest(content) != entry["sha256"]:
            raise SystemExit(f"El archivo {path} del respaldo está alterado.")
        client.request("POST", f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(path)}", content,
                       {"Content-Type": "application/octet-stream", "x-upsert": "false"})
        print(f"{number}/{len(manifest['archivos'])} {path}")


def main(argv: list) -> None:
    if len(argv) != 2 or argv[0] not in ("crear", "verificar", "ensayo", "restaurar", "subir"):
        raise SystemExit(__doc__)
    action, folder = argv[0], Path(argv[1])
    if action == "crear":
        create(folder)
    elif action == "verificar":
        verify(folder)
    elif action == "subir":
        upload(folder)
    else:
        verify(folder)
        _, tables = read_backup(folder)
        name = "ensayo_restauracion.sql" if action == "ensayo" else "restaurar.sql"
        content = rehearsal_sql(tables) if action == "ensayo" else restore_sql(tables)
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"Escrito {folder / name}")


if __name__ == "__main__":
    main(sys.argv[1:])
