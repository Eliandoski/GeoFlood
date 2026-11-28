"""Rutas de administración: cuentas (RF-016) e incidentes y cambios operativos (RNF-OTR-003).

La base vuelve a comprobar cada permiso y guarda la bitácora. Las contraseñas solo pasan a Supabase Auth:
no se registran ni se devuelven.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from .auth import Principal, require
from .errors import ApiError
from .schemas import AccountCreate, AccountUpdate, IncidentRequest, PasswordReset, ResolveRequest

log = logging.getLogger("geoflood.accounts")
router = APIRouter()


@router.get("/v1/users")
def list_accounts(request: Request, principal: Principal = Depends(require("users.manage"))):
    return {"accounts": request.app.state.gateway.rpc("list_accounts", {"p_actor": principal.user_id})}


@router.post("/v1/users", status_code=201)
def create_account(body: AccountCreate, request: Request, principal: Principal = Depends(require("users.manage"))):
    gateway = request.app.state.gateway
    user_id = gateway.create_user(body.email, body.password.get_secret_value(), body.full_name)
    try:
        gateway.rpc(
            "set_account",
            {
                "p_actor": principal.user_id,
                "p_user": user_id,
                "p_full_name": body.full_name,
                "p_roles": body.roles,
                "p_active": True,
            },
        )
    except Exception:
        # Sin roles la cuenta quedaría a medias y todavía no tiene historial: se retira.
        try:
            gateway.delete_user(user_id)
        except Exception:
            log.exception("No se pudo retirar una cuenta incompleta")
        raise
    gateway.rpc("record_account_event", {"p_actor": principal.user_id, "p_user": user_id, "p_event": "account.created"})
    return {"user_id": user_id}


@router.post("/v1/users/{user_id}")
def update_account(
    user_id: UUID, body: AccountUpdate, request: Request, principal: Principal = Depends(require("users.manage"))
):
    gateway = request.app.state.gateway
    gateway.rpc(
        "set_account",
        {
            "p_actor": principal.user_id,
            "p_user": str(user_id),
            "p_full_name": body.full_name,
            "p_roles": body.roles,
            "p_active": body.is_active,
        },
    )
    # Los permisos ya cambiaron en la base; además se impide iniciar sesión a las cuentas desactivadas.
    gateway.set_user_banned(str(user_id), not body.is_active)
    return {"user_id": str(user_id), "is_active": body.is_active}


@router.post("/v1/users/{user_id}/password")
def reset_password(
    user_id: UUID, body: PasswordReset, request: Request, principal: Principal = Depends(require("users.manage"))
):
    gateway = request.app.state.gateway
    if not any(a["user_id"] == str(user_id) for a in gateway.rpc("list_accounts", {"p_actor": principal.user_id})):
        raise ApiError(404, "not_found", "La cuenta no existe.")
    gateway.set_user_password(str(user_id), body.password.get_secret_value())
    gateway.rpc(
        "record_account_event",
        {"p_actor": principal.user_id, "p_user": str(user_id), "p_event": "account.password_reset"},
    )
    return {"user_id": str(user_id)}


@router.post("/v1/incidents", status_code=201)
def record_incident(
    body: IncidentRequest, request: Request, principal: Principal = Depends(require("operations.manage"))
):
    incident = request.app.state.gateway.rpc(
        "record_incident", {"p_actor": principal.user_id, "p": body.model_dump(mode="json", exclude_none=True)}
    )
    return {"incident_id": incident}


@router.post("/v1/incidents/{incident_id}/resolve")
def resolve_incident(
    incident_id: UUID,
    body: ResolveRequest,
    request: Request,
    principal: Principal = Depends(require("operations.manage")),
):
    request.app.state.gateway.rpc(
        "resolve_incident",
        {"p_actor": principal.user_id, "p_incident": str(incident_id), "p_resolution": body.resolution},
    )
    return {"incident_id": str(incident_id), "status": "resolved"}
