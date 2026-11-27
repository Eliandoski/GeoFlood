import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.auth import TokenVerifier
from app.errors import ApiError
from app.main import create_app

KEY = ec.generate_private_key(ec.SECP256R1())
ISSUER = "https://proyecto.supabase.co/auth/v1"
ANALYST, VIEWER, NOBODY, PUBLISHER = (str(uuid.uuid4()) for _ in range(4))


class Keys:
    def get_signing_key_from_jwt(self, token):
        jwt.get_unverified_header(token)
        return type("K", (), {"key": KEY.public_key()})()


class Runner:
    def __init__(self):
        self.jobs, self.fail = [], False

    def start(self, job_id):
        if self.fail:
            raise RuntimeError("sin permiso en Cloud Run")
        self.jobs.append(job_id)
        return "ejecucion-1"


def token(user, key=KEY, **changes):
    claims = {
        "sub": user,
        "aud": "authenticated",
        "iss": ISSUER,
        "role": "authenticated",
        "exp": int(time.time()) + 600,
    } | changes
    return jwt.encode(claims, key, algorithm="ES256")


def auth(user, **changes):
    return {"Authorization": f"Bearer {token(user, **changes)}"}


BODY = {
    "category": "perimeter",
    "layer_name": "Perímetro urbano",
    "source_name": "Municipio",
    "source_date": "2026-01-15",
    "license_terms": "Uso académico",
    "filename": "Perímetro Urbano (v2).geojson",
    "size_bytes": 1200,
}


@pytest.fixture
def context(settings, gateway):
    gateway.access = {
        ANALYST: {"permissions": ["layers.read", "layers.import", "layers.process"], "roles": []},
        VIEWER: {"permissions": ["layers.read"], "roles": []},
        PUBLISHER: {"permissions": ["layers.publish"], "roles": []},
    }
    runner = Runner()
    app = create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), runner)
    return TestClient(app), gateway, runner


def stored_version(gateway, tmp_path, upload=True):
    version = str(uuid.uuid4())
    path = f"uploads/{ANALYST}/{version}/p.geojson"
    gateway.versions[version] = {"id": version, "upload_path": path}
    if upload:
        file = tmp_path / "p.geojson"
        file.write_text("{}")
        gateway.put(path, file)
    return version, path


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer basura"},
        auth(ANALYST, exp=1),
        auth(ANALYST, aud="anon"),
        auth(ANALYST, iss="https://otro.supabase.co/auth/v1"),
        auth(ANALYST, role="anon"),
        {"Authorization": f"Bearer {token(ANALYST, key=ec.generate_private_key(ec.SECP256R1()))}"},
        {"Authorization": f"Bearer {jwt.encode({'sub': ANALYST}, 'x' * 40, algorithm='HS256')}"},
    ],
)
def test_requests_without_a_valid_session_are_rejected(context, headers):
    client, gateway, runner = context
    response = client.post("/v1/imports", json=BODY, headers=headers)
    assert response.status_code == 401
    assert not gateway.called("create_upload") and not runner.jobs


@pytest.mark.parametrize("user", [VIEWER, NOBODY])
def test_import_and_processing_require_permission(context, tmp_path, user):
    client, gateway, runner = context
    version, path = stored_version(gateway, tmp_path)
    assert client.post("/v1/imports", json=BODY, headers=auth(user)).status_code == 403
    response = client.post(f"/v1/imports/{version}/process", json={"object_path": path}, headers=auth(user))
    assert response.status_code == 403
    assert client.post(f"/v1/layer-versions/{version}/normalize", headers=auth(user)).status_code == 403
    assert client.post(f"/v1/layer-versions/{version}/publish", headers=auth(user)).status_code == 403
    assert not gateway.called("create_upload") and not gateway.called("request_job") and not runner.jobs


def test_only_publishers_can_publish(context):
    client, gateway, _ = context
    version = str(uuid.uuid4())
    assert client.post(f"/v1/layer-versions/{version}/publish", headers=auth(ANALYST)).status_code == 403
    assert client.post(f"/v1/layer-versions/{version}/publish", headers=auth(PUBLISHER)).status_code == 200
    assert gateway.called("publish_layer_version") == [{"p_actor": PUBLISHER, "p_version": version}]


def test_import_registers_a_safe_filename_for_the_session_user(context):
    client, gateway, _ = context
    response = client.post("/v1/imports", json=BODY, headers=auth(ANALYST))
    assert response.status_code == 201, response.text
    call = gateway.called("create_upload")[0]
    assert call["p_actor"] == ANALYST and call["p"]["filename"] == "Perimetro_Urbano_v2.geojson"
    assert response.json()["bucket"] == "geodata"


@pytest.mark.parametrize(
    "change,status",
    [
        ({"filename": "capa.exe"}, 422),
        ({"filename": "capa.tif"}, 422),
        ({"category": "elevation", "filename": "x.geojson"}, 422),
        ({"source_date": "2099-01-01"}, 422),
        ({"source_url": "javascript:alert(1)"}, 422),
        ({"created_by": VIEWER}, 422),
        ({"size_bytes": 60 * 1024 * 1024}, 413),
    ],
)
def test_import_validation(context, change, status):
    client, gateway, _ = context
    response = client.post("/v1/imports", json=BODY | change, headers=auth(ANALYST))
    assert response.status_code == status, response.text
    assert response.json()["error"]["message"]
    assert not gateway.called("create_upload")


def test_process_checks_the_reference_then_launches_the_job(context, tmp_path):
    client, gateway, runner = context
    version, path = stored_version(gateway, tmp_path)
    url = f"/v1/imports/{version}/process"
    wrong = client.post(url, json={"object_path": "uploads/otro/archivo"}, headers=auth(ANALYST))
    assert wrong.status_code == 400 and not runner.jobs
    response = client.post(url, json={"object_path": path}, headers=auth(ANALYST))
    assert response.status_code == 202, response.text
    assert runner.jobs == [response.json()["job_id"]]
    assert gateway.called("set_job_execution")[0]["p_ref"] == "ejecucion-1"


def test_process_requires_the_uploaded_file(context, tmp_path):
    client, gateway, runner = context
    version, path = stored_version(gateway, tmp_path, upload=False)
    response = client.post(f"/v1/imports/{version}/process", json={"object_path": path}, headers=auth(ANALYST))
    assert response.status_code == 409 and response.json()["error"]["code"] == "file_missing"
    assert not runner.jobs


def test_failure_to_launch_is_recorded(context, tmp_path):
    client, gateway, runner = context
    runner.fail = True
    version, path = stored_version(gateway, tmp_path)
    response = client.post(f"/v1/imports/{version}/process", json={"object_path": path}, headers=auth(ANALYST))
    assert response.status_code == 502
    assert gateway.called("fail_job")[0]["p_code"] == "trigger_failed"


def test_database_conflicts_reach_the_client(context, tmp_path):
    client, gateway, _ = context
    gateway.rpc_errors["request_job"] = ApiError(409, "conflict", "Ya hay un trabajo en curso.")
    version, path = stored_version(gateway, tmp_path)
    response = client.post(f"/v1/imports/{version}/process", json={"object_path": path}, headers=auth(ANALYST))
    assert response.status_code == 409 and "en curso" in response.json()["error"]["message"]


def test_cors_only_allows_configured_origins(context):
    client, _, _ = context
    allowed = client.options(
        "/v1/imports",
        headers={"Origin": "https://visor.example", "Access-Control-Request-Method": "POST"},
    )
    assert allowed.headers["access-control-allow-origin"] == "https://visor.example"
    other = client.options(
        "/v1/imports", headers={"Origin": "https://ajeno.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in other.headers


def test_health_is_light_and_native_versions_are_available(context):
    client, _, _ = context
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/health/native").json()["rasterio_gdal"]


def test_pending_jobs_are_recovered_when_the_service_starts(settings, gateway):
    runner = Runner()
    recovered = []
    runner.recover = lambda: recovered.append(True) or 1
    with TestClient(create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), runner)):
        assert recovered == [True]
