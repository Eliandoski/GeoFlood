import httpx
import pytest

from app.errors import ApiError
from app.jobs import CloudRunJobRunner
from app.supabase import SupabaseGateway


def gateway_answering(settings, status, body):
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    return SupabaseGateway(settings, httpx.Client(transport=transport, base_url=settings.base_url))


@pytest.mark.parametrize(
    "code,message,status,expected",
    [
        ("42501", "forbidden: falta el permiso layers.publish", 403, "No tienes permiso para esta operación."),
        ("P0002", "not_found: la versión no existe", 404, "La versión no existe."),
        ("P0001", "conflict: solo se publican versiones válidas", 409, "Solo se publican versiones válidas."),
        ("XX000", "detalle interno", 502, None),
    ],
)
def test_sql_errors_become_http_errors(settings, code, message, status, expected):
    gateway = gateway_answering(settings, 400, {"code": code, "message": message})
    with pytest.raises(ApiError) as error:
        gateway.rpc("publish_layer_version", {})
    assert error.value.status == status
    if expected:
        assert error.value.message == expected
    assert "detalle interno" not in error.value.message


def test_secret_key_only_travels_in_the_apikey_header(settings):
    gateway = SupabaseGateway(settings)
    assert gateway._client.headers["apikey"] == "sb_secret_prueba"
    assert "authorization" not in gateway._client.headers


def test_cloud_run_job_receives_the_job_id(settings):
    sent = {}

    class Session:
        def post(self, url, json, timeout):
            sent.update(url=url, body=json)
            return httpx.Response(200, json={"metadata": {"name": "ejecuciones/x"}}, request=httpx.Request("POST", url))

    runner = CloudRunJobRunner(settings.model_copy(update={"gcp_project_id": "mi-proyecto"}), Session())
    assert runner.start("abc") == "ejecuciones/x"
    assert sent["url"].endswith("/projects/mi-proyecto/locations/us-central1/jobs/geoflood-worker:run")
    assert sent["body"]["overrides"]["containerOverrides"][0]["env"] == [{"name": "JOB_ID", "value": "abc"}]


def test_wildcard_origin_is_refused(settings):
    with pytest.raises(ValueError):
        type(settings)(
            _env_file=None, supabase_url="https://x.supabase.co", supabase_secret_key="k", allowed_origins="*"
        )
