"""RNF-BDD-004 · El respaldo detecta cambios y genera una restauración segura."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "respaldo" / "respaldo.py"
spec = importlib.util.spec_from_file_location("respaldo", SCRIPT)
respaldo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(respaldo)

FILE = b"contenido del archivo"
PATH = "uploads/u/v/capa.tif"


class FakeSupabase:
    url = "https://proyecto.supabase.co"

    def rows(self, table, order):
        if table == "layer_assets":
            return [{"id": "a", "object_path": PATH, "sha256": respaldo.digest(FILE)}]
        if table == "roles":
            return [{"code": "admin", "name": "Administrador", "description": "x"}]
        if table == "profiles":
            return [{"user_id": "u", "full_name": "Persona", "is_active": True}]
        return []

    def request(self, method, path, *args, **kwargs):
        return FILE


@pytest.fixture
def backup(tmp_path, monkeypatch):
    monkeypatch.setattr(respaldo, "Supabase", FakeSupabase)
    folder = tmp_path / "respaldo"
    respaldo.main(["crear", str(folder)])
    return folder


def test_a_backup_holds_tables_files_and_checksums(backup, capsys):
    manifest = json.loads((backup / "manifiesto.json").read_text(encoding="utf-8"))
    assert set(manifest["tablas"]) == set(respaldo.TABLES)
    assert manifest["archivos"] == {PATH: {"bytes": len(FILE), "sha256": respaldo.digest(FILE)}}
    respaldo.main(["verificar", str(backup)])
    assert "Respaldo íntegro" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        respaldo.main(["crear", str(backup)])  # no sobrescribe


@pytest.mark.parametrize("damage", ["archivo", "tabla", "falta"])
def test_any_change_is_detected(backup, damage):
    if damage == "archivo":
        (backup / "archivos" / PATH).write_bytes(b"otro")
    elif damage == "tabla":
        (backup / "tablas" / "roles.json").write_text("[]", encoding="utf-8")
    else:
        (backup / "archivos" / PATH).unlink()
    with pytest.raises(SystemExit) as error:
        respaldo.main(["verificar", str(backup)])
    assert "NO válido" in str(error.value)


def test_a_file_that_differs_from_the_database_aborts_the_backup(tmp_path, monkeypatch):
    class Altered(FakeSupabase):
        def request(self, method, path, *args, **kwargs):
            return b"alterado"

    monkeypatch.setattr(respaldo, "Supabase", Altered)
    with pytest.raises(SystemExit) as error:
        respaldo.main(["crear", str(tmp_path / "x")])
    assert "SHA-256" in str(error.value)


def test_the_rehearsal_never_commits_and_the_restore_refuses_existing_data(backup):
    respaldo.main(["ensayo", str(backup)])
    respaldo.main(["restaurar", str(backup)])
    rehearsal = (backup / "ensayo_restauracion.sql").read_text(encoding="utf-8")
    assert rehearsal.rstrip().endswith("rollback;") and "commit;" not in rehearsal
    assert "insert into public." not in rehearsal and "delete from" not in rehearsal
    restore = (backup / "restaurar.sql").read_text(encoding="utf-8")
    assert "ya tiene datos" in restore and restore.rstrip().endswith("commit;")
    # Los roles los crean las migraciones; las cuentas solo se restauran si existen.
    assert "insert into public.roles " not in restore
    assert "from auth.users u where u.id = r.user_id" in restore


def test_data_cannot_break_out_of_the_sql_literal():
    with pytest.raises(SystemExit):
        respaldo.literal([{"x": "$respaldo$; drop table x; --"}])


def test_every_table_of_the_migrations_is_backed_up():
    import re

    migrations = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
    sql = "\n".join(p.read_text(encoding="utf-8") for p in migrations.glob("*.sql"))
    created = set(re.findall(r"create table public\.(\w+)", sql))
    assert created == set(respaldo.TABLES)
