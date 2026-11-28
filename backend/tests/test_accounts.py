"""Administración: cuentas, contraseñas, incidentes y la API de Auth."""

import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from test_api import ANALYST, VIEWER, Keys, Runner, auth

from app.auth import TokenVerifier
from app.errors import ApiError, validation_message
from app.geo.common import validity_in_spanish
from app.main import create_app
from app.supabase import SupabaseGateway

ADMIN = ANALYST
NEW = str(uuid.uuid4())
PASSWORD = "clave-larga-de-prueba"
BODY = {"email": "persona@example.org", "full_name": "Persona", "password": PASSWORD, "roles": ["analyst"]}


@pytest.fixture
def admin(settings, gateway):
    gateway.access = {
        ADMIN: {"permissions": ["users.manage", "operations.manage"]},
        VIEWER: {"permissions": ["layers.read", "audit.read"]},
    }
    done = []
    gateway.create_user = lambda email, password, name: done.append(("create", email, name)) or NEW
    gateway.delete_user = lambda user: done.append(("delete", user))
    gateway.set_user_banned = lambda user, banned: done.append(("ban", user, banned))
    gateway.set_user_password = lambda user, password: done.append(("password", user))
    original = gateway.rpc

    def rpc(name, params=None):
        answer = original(name, params)
        if name == "list_accounts":
            return [{"user_id": NEW, "email": "persona@example.org"}]
        if name == "record_incident":
            return "incidente"
        return answer

    gateway.rpc = rpc
    app = create_app(settings, gateway, TokenVerifier(settings.base_url, Keys()), Runner())
    return TestClient(app), done


@pytest.mark.parametrize(
    "method,url,body",
    [
        ("get", "/v1/users", None),
        ("post", "/v1/users", BODY),
        ("post", f"/v1/users/{NEW}", {"full_name": "x", "roles": [], "is_active": True}),
        ("post", f"/v1/users/{NEW}/password", {"password": PASSWORD}),
        ("post", "/v1/incidents", {"kind": "change", "title": "Cambio"}),
        ("post", f"/v1/incidents/{NEW}/resolve", {"resolution": "listo"}),
    ],
)
def test_administration_requires_a_session_and_the_permission(admin, gateway, method, url, body):
    client, done = admin
    options = {"json": body} if body else {}
    assert getattr(client, method)(url, **options).status_code == 401
    assert getattr(client, method)(url, headers=auth(VIEWER), **options).status_code == 403
    assert not done and [name for name, _ in gateway.calls] == ["get_user_access"]


def test_an_account_is_created_with_roles_and_audited_without_the_password(admin, gateway):
    client, done = admin
    response = client.post("/v1/users", json=BODY, headers=auth(ADMIN))
    assert response.status_code == 201 and response.json() == {"user_id": NEW}
    assert done == [("create", "persona@example.org", "Persona")]
    assert gateway.called("set_account")[0]["p_roles"] == ["analyst"]
    assert gateway.called("record_account_event")[0]["p_event"] == "account.created"
    assert PASSWORD not in json.dumps(gateway.calls) and PASSWORD not in response.text


def test_a_half_created_account_is_removed(admin, gateway):
    client, done = admin
    gateway.rpc_errors["set_account"] = ApiError(409, "conflict", "Hay un rol desconocido.")
    assert client.post("/v1/users", json=BODY, headers=auth(ADMIN)).status_code == 409
    assert done[-1] == ("delete", NEW) and not gateway.called("record_account_event")


@pytest.mark.parametrize(
    "change",
    [{"email": "sin-arroba"}, {"password": "corta"}, {"roles": []}, {"roles": ["root"]}, {"extra": 1}],
)
def test_invalid_accounts_are_rejected_without_echoing_the_password(admin, change):
    client, done = admin
    response = client.post("/v1/users", json=BODY | change, headers=auth(ADMIN))
    assert response.status_code == 422 and not done
    assert PASSWORD not in response.text and "corta" not in response.text


def test_deactivating_blocks_sign_in_and_listing_returns_accounts(admin, gateway):
    client, done = admin
    body = {"full_name": "Persona", "roles": ["planner"], "is_active": False}
    assert client.post(f"/v1/users/{NEW}", json=body, headers=auth(ADMIN)).status_code == 200
    assert done == [("ban", NEW, True)]
    assert client.get("/v1/users", headers=auth(ADMIN)).json()["accounts"][0]["user_id"] == NEW
    gateway.rpc_errors["set_account"] = ApiError(409, "conflict", "No puedes desactivar tu cuenta.")
    assert client.post(f"/v1/users/{ADMIN}", json=body, headers=auth(ADMIN)).status_code == 409
    assert done == [("ban", NEW, True)]  # si la base se niega, no se toca Auth


def test_password_reset_only_for_existing_accounts(admin, gateway):
    client, done = admin
    body = {"password": PASSWORD}
    assert client.post(f"/v1/users/{uuid.uuid4()}/password", json=body, headers=auth(ADMIN)).status_code == 404
    assert not done
    assert client.post(f"/v1/users/{NEW}/password", json=body, headers=auth(ADMIN)).status_code == 200
    assert done == [("password", NEW)]
    assert gateway.called("record_account_event")[0]["p_event"] == "account.password_reset"


def test_incidents_are_recorded_and_closed(admin, gateway):
    client, _ = admin
    body = {"kind": "incident", "title": "Servicio caído", "occurred_at": "2026-11-28T10:00:00-05:00"}
    assert client.post("/v1/incidents", json=body, headers=auth(ADMIN)).json() == {"incident_id": "incidente"}
    assert gateway.called("record_incident")[0]["p"]["severity"] == "low"
    naive = body | {"occurred_at": "2026-11-28T10:00:00"}
    assert client.post("/v1/incidents", json=naive, headers=auth(ADMIN)).status_code == 422
    url = f"/v1/incidents/{uuid.uuid4()}/resolve"
    assert client.post(url, json={"resolution": "  "}, headers=auth(ADMIN)).status_code == 422
    assert client.post(url, json={"resolution": "Reiniciado"}, headers=auth(ADMIN)).json()["status"] == "resolved"


def gateway_answering(settings, handler):
    return SupabaseGateway(settings, httpx.Client(base_url=settings.base_url, transport=httpx.MockTransport(handler)))


def test_auth_administration_calls(settings):
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        return httpx.Response(200, json={"id": NEW})

    gateway = gateway_answering(settings, handler)
    assert gateway.create_user("a@example.org", PASSWORD, "A") == NEW
    gateway.set_user_banned(NEW, True)
    gateway.set_user_banned(NEW, False)
    gateway.set_user_password(NEW, PASSWORD)
    gateway.delete_user(NEW)
    assert seen[0][:2] == ("POST", "/auth/v1/admin/users") and seen[0][2]["email_confirm"] is True
    assert [s[2] for s in seen[1:3]] == [{"ban_duration": "876000h"}, {"ban_duration": "none"}]
    assert seen[4][:2] == ("DELETE", f"/auth/v1/admin/users/{NEW}")


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (422, {"error_code": "email_exists"}, (409, "conflict")),
        (422, {"error_code": "weak_password"}, (422, "weak_password")),
        (500, "fallo", (502, "auth_error")),
    ],
)
def test_auth_errors_are_translated(settings, status, body, expected):
    handler = lambda request: (  # noqa: E731
        httpx.Response(status, text=body) if isinstance(body, str) else httpx.Response(status, json=body)
    )
    with pytest.raises(ApiError) as error:
        gateway_answering(settings, handler).create_user("a@example.org", PASSWORD, "A")
    assert (error.value.status, error.value.code) == expected and PASSWORD not in error.value.message


def test_geometry_reasons_are_in_spanish():
    assert validity_in_spanish("Self-intersection[-79.65 0.96]") == "el contorno se cruza consigo mismo [-79.65 0.96]"
    assert validity_in_spanish("Valid Geometry") == "Valid Geometry"


def test_request_errors_are_explained_in_spanish(admin):
    client, _ = admin
    response = client.post("/v1/users", json={"email": "x", "roles": ["root"], "otro": 1}, headers=auth(ADMIN))
    message = response.json()["error"]["message"]
    for expected in (
        "email: no tiene el formato esperado",
        "password: es obligatorio",
        "roles.0: no es un valor admitido",
        "otro: no se admite",
    ):
        assert expected in message
    assert validation_message({"type": "desconocido", "msg": "Something odd"}) == "no es válido"
    assert validation_message({"type": "greater_than_equal", "ctx": {"ge": 2}}) == "debe ser 2 o más"
