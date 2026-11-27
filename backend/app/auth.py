"""Verificación del JWT de Supabase Auth y de los permisos vigentes de la cuenta."""

from dataclasses import dataclass

import jwt
from fastapi import Depends, Request

from .errors import ApiError


class TokenVerifier:
    """Valida firma (claves públicas del proyecto), emisor, audiencia y vencimiento."""

    ALGORITHMS = ("ES256", "RS256")

    def __init__(self, supabase_url: str, jwk_client=None):
        self.issuer = f"{supabase_url.rstrip('/')}/auth/v1"
        self._jwks = jwk_client or jwt.PyJWKClient(
            f"{self.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=600, timeout=10
        )

    def verify(self, token: str) -> dict:
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=list(self.ALGORITHMS),
                audience="authenticated",
                issuer=self.issuer,
                leeway=10,
                options={"require": ["exp", "sub"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise ApiError(503, "auth_unavailable", "No se pudo verificar la sesión. Inténtalo de nuevo.") from exc
        except jwt.PyJWTError as exc:
            raise ApiError(401, "invalid_token", "La sesión no es válida o venció. Vuelve a ingresar.") from exc
        if claims.get("role") != "authenticated" or claims.get("is_anonymous"):
            raise ApiError(401, "invalid_token", "Se necesita una cuenta autorizada.")
        return claims


@dataclass(frozen=True)
class Principal:
    user_id: str
    full_name: str
    roles: tuple
    permissions: frozenset


def get_principal(request: Request) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "missing_token", "Inicia sesión para continuar.")
    claims = request.app.state.verifier.verify(token.strip())
    # Los permisos se leen en cada solicitud: desactivar una cuenta surte efecto de inmediato.
    access = request.app.state.gateway.rpc("get_user_access", {"p_user": claims["sub"]}) or {}
    return Principal(
        user_id=claims["sub"],
        full_name=access.get("full_name", ""),
        roles=tuple(access.get("roles", [])),
        permissions=frozenset(access.get("permissions", [])),
    )


def require(permission: str):
    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if permission not in principal.permissions:
            raise ApiError(403, "forbidden", "Tu cuenta no tiene permiso para esta operación.")
        return principal

    return dependency
