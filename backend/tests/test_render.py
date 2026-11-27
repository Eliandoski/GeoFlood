"""La configuración de Render debe ser aceptada por la aplicación y caber en el plan gratuito."""

import re
from pathlib import Path

from app.config import Settings

BLUEPRINT = Path(__file__).resolve().parents[2] / "render.yaml"


def blueprint_env() -> dict:
    text = BLUEPRINT.read_text(encoding="utf-8")
    pairs = re.findall(r'- key: (\w+)\n\s+value: "?([^"\n]+)"?', text)
    return dict(pairs)


def test_render_environment_is_valid(monkeypatch):
    env = blueprint_env()
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_prueba")
    settings = Settings(_env_file=None)
    assert settings.job_runner == "local"
    assert settings.max_upload_bytes == 25 * 1024 * 1024
    assert settings.max_features == 15_000 and settings.max_raster_samples == 10_000_000
    # Un trabajo no puede darse por abandonado antes de agotar su tiempo máximo.
    assert settings.job_stale_minutes * 60 > settings.job_timeout_seconds


def test_render_blueprint_keeps_the_secret_out_of_the_repository():
    text = BLUEPRINT.read_text(encoding="utf-8")
    assert re.search(r"- key: SUPABASE_SECRET_KEY\n\s+sync: false", text)
    assert not re.search(r"sb_secret_[A-Za-z0-9_-]{10,}", text)
    assert "plan: free" in text and "rootDir: backend" in text
