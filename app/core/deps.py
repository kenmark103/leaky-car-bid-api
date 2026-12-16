from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import get_settings
from app.core.context import RequestContext
from app.core.db import tx
from app.core.errors import DomainError, forbidden, unauthorized
from app.core.oidc import validate_bidder_token, validate_staff_token
from app.core.security import decode_token, is_revoked


@dataclass
class TxHandle:
    conn: AsyncConnection
    ctx: RequestContext
    pool: str
    staff: dict[str, Any] | None = None
    bidder: dict[str, Any] | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _request_context(request: Request) -> RequestContext:
    existing = getattr(request.state, "ctx", None)
    if existing is None:
        existing = RequestContext(
            request_id=getattr(request.state, "request_id", None) or RequestContext().request_id,
            ip=getattr(request.state, "client_ip", None),
            user_agent=request.headers.get("user-agent"),
        )
        request.state.ctx = existing
    return existing


async def _bind_actor(handle: TxHandle) -> None:
    for key, value in handle.ctx.gucs():
        await handle.conn.execute(text("SELECT set_config(:k, :v, true)"), {"k": key, "v": value})


bind_actor = _bind_actor


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized("Missing bearer token")
    return token.strip()


def idempotency_key(request: Request) -> str:
    key = (request.headers.get("idempotency-key") or "").strip()
    if not key:
        raise DomainError(400, "idempotency_key_required", "Idempotency-Key header is required")
    if len(key) > 200:
        raise DomainError(400, "invalid_idempotency_key", "Idempotency-Key is too long")
    return key


@asynccontextmanager
async def _tx_for(pool: str, request: Request):
    ctx = _request_context(request)
    async with tx(pool, ctx) as conn:
        yield TxHandle(conn=conn, ctx=ctx, pool=pool)


async def app_tx(request: Request):
    async with _tx_for("app", request) as handle:
        yield handle


async def backoffice_tx(request: Request):
    async with _tx_for("backoffice", request) as handle:
        yield handle


async def worker_tx(request: Request):
    async with _tx_for("worker", request) as handle:
        handle.ctx.actor_type = "system"
        yield handle


async def current_bidder(handle: TxHandle = Depends(app_tx), request: Request = None) -> TxHandle:
    settings = get_settings()
    token = bearer_token(request)
    if settings.KEYCLOAK_BIDDER_AUTH_ENABLED:
        payload = await validate_bidder_token(token, settings)
        issuer = str(payload["iss"])
        subject = str(payload["sub"])
        row = (
            await handle.conn.execute(
                text(
                    "SELECT id, bidder_number, status, full_name, email, mobile_e164, mobile_verified_at "
                    "FROM lb.bidders WHERE oidc_issuer = :issuer AND oidc_subject = :subject"
                ),
                {"issuer": issuer, "subject": subject},
            )
        ).mappings().first()
        if row is None:
            raise unauthorized("Bidder identity is not bound")
    else:
        payload = decode_token(token, "bidder_access")
        bidder_id = payload.get("sub")
        row = (
            await handle.conn.execute(
                text("SELECT id, bidder_number, status, full_name, email, mobile_e164 FROM lb.bidders WHERE id = :id"),
                {"id": bidder_id},
            )
        ).mappings().first()
    if not settings.KEYCLOAK_BIDDER_AUTH_ENABLED and is_revoked(payload.get("jti")):
        raise unauthorized("Session has been signed out")
    if row is None:
        raise unauthorized("Bidder not found")
    if row["status"] == "suspended":
        raise DomainError(403, "bidder_suspended", "This bidder account is suspended")
    if row["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is closed")
    handle.extra["oidc_claims"] = payload if settings.KEYCLOAK_BIDDER_AUTH_ENABLED else None
    handle.ctx.actor_id = str(row["id"])
    handle.ctx.actor_type = "bidder"
    handle.ctx.actor_role = None
    handle.bidder = {**dict(row), "id": str(row["id"])}
    await _bind_actor(handle)
    return handle


async def onboarding_bidder(handle: TxHandle = Depends(app_tx), request: Request = None) -> TxHandle:
    """Authenticate a verified bidder identity before a local profile exists."""
    settings = get_settings()
    token = bearer_token(request)
    if settings.KEYCLOAK_BIDDER_AUTH_ENABLED:
        payload = await validate_bidder_token(token, settings)
        if payload.get("phone_number_verified") is not True:
            raise DomainError(403, "phone_not_verified", "Verify the bidder phone in Keycloak first")
        issuer, subject = str(payload["iss"]), str(payload["sub"])
        row = (await handle.conn.execute(text(
            "SELECT id, bidder_number, status, full_name, email, mobile_e164, mobile_verified_at "
            "FROM lb.bidders WHERE oidc_issuer = :issuer AND oidc_subject = :subject"
        ), {"issuer": issuer, "subject": subject})).mappings().first()
        handle.extra["oidc_claims"] = payload
        handle.extra["oidc_issuer"] = issuer
        handle.extra["oidc_subject"] = subject
        handle.extra["verified_mobile"] = str(payload.get("phone_number") or "")
    else:
        payload = decode_token(token, "bidder_access")
        row = (await handle.conn.execute(text(
            "SELECT id, bidder_number, status, full_name, email, mobile_e164, mobile_verified_at "
            "FROM lb.bidders WHERE id = :id"
        ), {"id": payload.get("sub")})).mappings().first()
        handle.extra["oidc_issuer"] = None
        handle.extra["oidc_subject"] = None
        handle.extra["verified_mobile"] = str(row["mobile_e164"]) if row else ""
    if row is not None and row["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is not active")
    handle.bidder = dict(row) if row else None
    handle.ctx.actor_id = str(row["id"]) if row else None
    handle.ctx.actor_type = "bidder"
    await _bind_actor(handle)
    return handle


async def current_staff(handle: TxHandle = Depends(backoffice_tx), request: Request = None) -> TxHandle:
    settings = get_settings()
    token = bearer_token(request)
    if settings.KEYCLOAK_ENABLED:
        claims = await validate_staff_token(token, settings)
        issuer = str(claims["iss"])
        subject = str(claims["sub"])
        row = (
            await handle.conn.execute(
                text(
                    "SELECT u.id AS staff_id, u.full_name, u.email, u.mobile_e164, u.status, "
                    "u.mfa_enabled, u.access_ends_at, u.last_active_at, u.activated_at, u.row_version "
                    "FROM lb.staff_users u WHERE u.oidc_issuer = :issuer AND u.oidc_subject = :subject"
                ),
                {"issuer": issuer, "subject": subject},
            )
        ).mappings().first()
        if row is None:
            raise unauthorized("Staff identity is not bound")
        if row["status"] != "active":
            raise unauthorized("Staff account is not active")
        if row["access_ends_at"] is not None:
            ended = (await handle.conn.execute(text("SELECT now() > :t"), {"t": row["access_ends_at"]})).scalar()
            if ended:
                raise unauthorized("Access has ended")
        staff_id = str(row["staff_id"])
        role_rows = (await handle.conn.execute(text(
            "SELECT r.code FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id "
            "WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL ORDER BY r.id"
        ), {"staff_id": staff_id})).scalars().all()
        perm_rows = (await handle.conn.execute(text(
            "SELECT DISTINCT p.code FROM lb.staff_roles sr JOIN lb.role_permissions rp ON rp.role_id = sr.role_id "
            "JOIN lb.permissions p ON p.id = rp.permission_id WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL"
        ), {"staff_id": staff_id})).scalars().all()
        staff = dict(row)
        yard_rows = (await handle.conn.execute(text("SELECT yard_id FROM lb.staff_yards WHERE staff_id = :staff_id"), {"staff_id": staff_id})).scalars().all()
        staff.update({"id": staff_id, "staff_id": staff_id, "session_id": None, "roles": list(role_rows), "permissions": set(perm_rows), "yard_ids": [str(x) for x in yard_rows]})
        handle.staff = staff
        handle.extra["oidc_claims"] = claims
        handle.ctx.actor_id = staff_id
        handle.ctx.actor_type = "staff"
        handle.ctx.actor_role = staff["roles"][0] if staff["roles"] else None
        await _bind_actor(handle)
        return handle

    payload = decode_token(token, "staff_access")
    sid = payload.get("sid")
    if not sid or is_revoked(payload.get("jti")):
        raise unauthorized("Session is not valid")
    row = (
        await handle.conn.execute(
            text(
                "SELECT s.id AS session_id, s.staff_id, s.revoked_at, u.full_name, u.email, u.mobile_e164, u.status, "
                "u.mfa_enabled, u.access_ends_at "
                "FROM lb.staff_sessions s JOIN lb.staff_users u ON u.id = s.staff_id WHERE s.id = :sid"
            ),
            {"sid": sid},
        )
    ).mappings().first()
    if row is None or row["revoked_at"] is not None or row["status"] != "active":
        raise unauthorized("Session is not valid")
    if row["access_ends_at"] is not None:
        ended = (await handle.conn.execute(text("SELECT now() > :t AS ended"), {"t": row["access_ends_at"]})).scalar()
        if ended:
            raise unauthorized("Access has ended")
    role_rows = (
        await handle.conn.execute(
            text(
                "SELECT r.code FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id "
                "WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL ORDER BY r.id"
            ),
            {"staff_id": row["staff_id"]},
        )
    ).scalars().all()
    perm_rows = (
        await handle.conn.execute(
            text(
                "SELECT DISTINCT p.code FROM lb.staff_roles sr "
                "JOIN lb.role_permissions rp ON rp.role_id = sr.role_id "
                "JOIN lb.permissions p ON p.id = rp.permission_id "
                "WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL"
            ),
            {"staff_id": row["staff_id"]},
        )
    ).scalars().all()
    await handle.conn.execute(
        text("UPDATE lb.staff_sessions SET last_seen_at = now() WHERE id = :sid"),
        {"sid": sid},
    )
    staff = dict(row)
    staff["id"] = str(row["staff_id"])
    staff["staff_id"] = str(row["staff_id"])
    staff["session_id"] = str(row["session_id"])
    staff["roles"] = list(role_rows)
    staff["permissions"] = set(perm_rows)
    yard_rows = (await handle.conn.execute(text("SELECT yard_id FROM lb.staff_yards WHERE staff_id = :staff_id"), {"staff_id": str(row["staff_id"])})).scalars().all()
    staff["yard_ids"] = [str(x) for x in yard_rows]
    handle.staff = staff
    handle.ctx.actor_id = str(row["staff_id"])
    handle.ctx.actor_type = "staff"
    handle.ctx.actor_role = staff["roles"][0] if staff["roles"] else None
    handle.ctx.session_id = str(sid)
    await _bind_actor(handle)
    return handle


def require_permission(code: str):
    async def _dep(handle: TxHandle = Depends(current_staff)) -> TxHandle:
        if code not in (handle.staff or {}).get("permissions", set()):
            raise forbidden(f"Missing permission: {code}")
        return handle

    _dep.__name__ = f"require_permission_{code.replace('.', '_')}"
    return _dep


def require_any_permission(*codes: str):
    async def _dep(handle: TxHandle = Depends(current_staff)) -> TxHandle:
        perms = (handle.staff or {}).get("permissions", set())
        if not any(c in perms for c in codes):
            raise forbidden("Missing permission")
        return handle

    _dep.__name__ = "require_any_" + "_".join(c.replace(".", "_") for c in codes)
    return _dep


async def staff_has_permission(handle: TxHandle, code: str) -> bool:
    return code in (handle.staff or {}).get("permissions", set())


async def assert_yard_access(handle: TxHandle, yard_id: str | None) -> None:
    if not yard_id:
        raise DomainError(422, "invalid_value", "yard_id is required")
    if handle.ctx.actor_role in {"admin", "supervisor"}:
        return
    if str(yard_id) not in (handle.staff or {}).get("yard_ids", []):
        raise forbidden("You are not assigned to this yard")


async def accessible_yard_ids(handle: TxHandle) -> list[str] | None:
    if handle.ctx.actor_role in {"admin", "supervisor"}:
        return None
    return [str(value) for value in (handle.staff or {}).get("yard_ids", [])]


async def reporting_tx(handle: TxHandle = Depends(current_staff)):
    async with tx("reporting", handle.ctx) as conn:
        yield TxHandle(conn=conn, ctx=handle.ctx, pool="reporting", staff=handle.staff)


async def auditor_tx(handle: TxHandle = Depends(current_staff)):
    async with tx("auditor", handle.ctx) as conn:
        yield TxHandle(conn=conn, ctx=handle.ctx, pool="auditor", staff=handle.staff)

def require_reporting_permission(code: str):
    async def _dep(handle: TxHandle = Depends(reporting_tx)) -> TxHandle:
        if code not in (handle.staff or {}).get("permissions", set()):
            raise forbidden(f"Missing permission: {code}")
        return handle
    _dep.__name__ = f"require_reporting_{code.replace('.', '_')}"
    return _dep

def require_auditor_permission(code: str):
    async def _dep(handle: TxHandle = Depends(auditor_tx)) -> TxHandle:
        if code not in (handle.staff or {}).get("permissions", set()):
            raise forbidden(f"Missing permission: {code}")
        return handle
    _dep.__name__ = f"require_auditor_{code.replace('.', '_')}"
    return _dep
