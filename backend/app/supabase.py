"""Acceso mínimo a Supabase (PostgREST y Storage) con la clave secreta del backend."""

from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from .config import Settings
from .errors import ApiError

# SQLSTATE usados por las funciones SQL → respuesta HTTP.
_SQL_ERRORS = {
    "42501": (403, "forbidden", "No tienes permiso para esta operación."),
    "P0002": (404, "not_found", "El recurso no existe."),
    "P0001": (409, "conflict", "La operación no es posible en el estado actual."),
    "23505": (409, "conflict", "Ya existe un registro igual o un trabajo en curso."),
}


class SupabaseGateway:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        key = settings.supabase_secret_key.get_secret_value()
        headers = {"apikey": key}
        # Las claves nuevas (sb_secret_…) viajan solo en `apikey`; las heredadas son JWT.
        if not key.startswith("sb_"):
            headers["Authorization"] = f"Bearer {key}"
        self._client = client or httpx.Client(
            base_url=settings.base_url, headers=headers, timeout=httpx.Timeout(60.0, connect=15.0)
        )

    def close(self) -> None:
        self._client.close()

    @staticmethod
    def _object_url(bucket: str, path: str, prefix: str = "/storage/v1/object") -> str:
        return f"{prefix}/{quote(bucket)}/{quote(path)}"

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            return self._client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(502, "supabase_unreachable", "No se pudo contactar a Supabase.") from exc

    def rpc(self, name: str, params: dict[str, Any] | None = None) -> Any:
        response = self._request("POST", f"/rest/v1/rpc/{name}", json=params or {})
        if response.is_success:
            return response.json() if response.content else None
        try:
            body = response.json()
        except ValueError:
            body = {}
        mapped = _SQL_ERRORS.get(str(body.get("code")))
        if mapped:
            status, code, fallback = mapped
            message = str(body.get("message", ""))
            # Las funciones propias anteponen "conflict: …" a un mensaje en español.
            if message.startswith(("conflict: ", "not_found: ")):
                message = message.split(": ", 1)[1]
                message = message[:1].upper() + message[1:] + "."
            else:
                message = fallback
            raise ApiError(status, code, message)
        raise ApiError(502, "supabase_error", f"Supabase rechazó la operación ({name}, HTTP {response.status_code}).")

    # -- Cuentas (API de administración de Auth) ------------------------------
    def _auth_admin(self, method: str, path: str, body: dict | None = None) -> dict:
        response = self._request(method, f"/auth/v1/admin/users{path}", json=body)
        if response.is_success:
            return response.json() if response.content else {}
        try:
            code = str(response.json().get("error_code", ""))
        except (ValueError, AttributeError):
            code = ""
        if code in ("email_exists", "user_already_exists"):
            raise ApiError(409, "conflict", "Ya existe una cuenta con ese correo.")
        if code == "weak_password":
            raise ApiError(422, "weak_password", "La contraseña es demasiado débil.")
        raise ApiError(502, "auth_error", f"Supabase Auth rechazó la operación (HTTP {response.status_code}).")

    def create_user(self, email: str, password: str, full_name: str) -> str:
        body = {"email": email, "password": password, "email_confirm": True, "user_metadata": {"full_name": full_name}}
        return self._auth_admin("POST", "", body)["id"]

    def delete_user(self, user_id: str) -> None:
        self._auth_admin("DELETE", f"/{quote(user_id)}")

    def set_user_banned(self, user_id: str, banned: bool) -> None:
        self._auth_admin("PUT", f"/{quote(user_id)}", {"ban_duration": "876000h" if banned else "none"})

    def set_user_password(self, user_id: str, password: str) -> None:
        self._auth_admin("PUT", f"/{quote(user_id)}", {"password": password})

    def select(self, table: str, params: dict[str, str]) -> list[dict]:
        response = self._request("GET", f"/rest/v1/{table}", params=params)
        if not response.is_success:
            raise ApiError(502, "supabase_error", f"No se pudo consultar {table} (HTTP {response.status_code}).")
        return response.json()

    def object_info(self, bucket: str, path: str) -> dict | None:
        response = self._request("GET", self._object_url(bucket, path, "/storage/v1/object/info"))
        if response.is_success:
            return response.json()
        if response.status_code in (400, 404):
            return None
        raise ApiError(502, "storage_error", f"Storage no respondió (HTTP {response.status_code}).")

    def download(self, bucket: str, path: str, destination: Path, max_bytes: int) -> None:
        written = 0
        with self._client.stream("GET", self._object_url(bucket, path)) as response:
            if not response.is_success:
                raise ApiError(502, "storage_error", f"No se pudo descargar el archivo (HTTP {response.status_code}).")
            with destination.open("wb") as handle:
                for chunk in response.iter_bytes(1024 * 1024):
                    written += len(chunk)
                    if written > max_bytes:
                        raise ApiError(413, "file_too_large", "El archivo supera el tamaño permitido.")
                    handle.write(chunk)

    def upload(self, bucket: str, path: str, source: Path, content_type: str) -> None:
        with source.open("rb") as handle:
            response = self._request(
                "POST",
                self._object_url(bucket, path),
                content=handle.read(),
                headers={"Content-Type": content_type, "x-upsert": "false"},
            )
        if not response.is_success:
            raise ApiError(
                502, "storage_error", f"No se pudo guardar un archivo derivado (HTTP {response.status_code})."
            )

    def remove(self, bucket: str, paths: list[str]) -> None:
        if paths:
            self._request("DELETE", f"/storage/v1/object/{quote(bucket)}", json={"prefixes": paths})
