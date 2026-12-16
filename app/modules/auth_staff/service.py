import hmac
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import text

from app.core.config import get_settings
from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import new_uuid
from app.core.security import (
    create_token,
    decode_token,
    decrypt_field,
    encrypt_field,
    generate_totp_secret,
    is_revoked,
    new_otp,
    revoke_jti,
    sha256_hex,
    totp_uri,
    verify_totp,
)
from app.integrations.sms import get_sms
from app.modules.auth_staff import repo

_wrong_codes: dict[str, int] = defaultdict(int)


def _require_legacy_auth() -> None:
    settings = get_settings()
    if settings.KEYCLOAK_ENABLED or not settings.LEGACY_STAFF_AUTH_ENABLED:
        raise DomainError(410, "keycloak_required", "Staff authentication is handled by Keycloak")


def _staff_profile(row: dict, roles: list[str], perms: list[str]) -> dict:
    return {
        "id": row["id"], "full_name": row["full_name"], "email": row["email"], "mobile_e164": row["mobile_e164"],
        "status": row["status"], "mfa_enabled": row["mfa_enabled"], "roles": roles, "permissions": perms,
        "last_active_at": row.get("last_active_at"), "activated_at": row.get("activated_at"),
        "row_version": row.get("row_version"),
    }


async def login(handle: TxHandle, email: str) -> dict:
    _require_legacy_auth()
    staff = await repo.find_staff_by_email(handle, email)
    if staff is None:
        raise DomainError(401, "invalid_credentials", "Email or sign-in code is incorrect")
    if staff["status"] == "invited":
        raise DomainError(403, "staff_not_active", "Activate your invitation before signing in")
    if staff["status"] != "active":
        raise DomainError(403, "staff_deactivated", "This staff account is deactivated")
    code = new_otp()
    token = create_token(
        staff["id"], "staff_otp", expires_minutes=5,
        extra={"code_hash": sha256_hex(code), "email": staff["email"]},
    )
    await get_sms().send(staff["mobile_e164"], f"Your LeakeyBid staff sign-in code is {code}. It expires in 5 minutes.")
    body = {"challenge_token": token, "expires_in_seconds": 300, "mfa_required": bool(staff["mfa_enabled"])}
    return body


async def verify_login(handle: TxHandle, challenge_token: str, code: str, totp_code: str | None) -> dict:
    _require_legacy_auth()
    payload = decode_token(challenge_token, "staff_otp")
    challenge_id = str(payload.get("jti") or challenge_token)
    if _wrong_codes[challenge_id] >= 5:
        raise DomainError(429, "staff_login_locked", "Too many wrong sign-in codes; request a new code")
    if not hmac.compare_digest(sha256_hex(code), str(payload.get("code_hash", ""))):
        _wrong_codes[challenge_id] += 1
        if _wrong_codes[challenge_id] >= 5:
            raise DomainError(429, "staff_login_locked", "Too many wrong sign-in codes; request a new code")
        raise DomainError(401, "invalid_code", "The sign-in code is incorrect")
    _wrong_codes.pop(challenge_id, None)
    staff = await repo.find_staff_by_id(handle, payload["sub"], with_secret=True)
    if staff is None or staff["status"] != "active":
        raise DomainError(401, "invalid_credentials", "Staff account is not active")
    if staff["access_ends_at"] is not None:
        ended = (await handle.conn.execute(
            text("SELECT now() > :t"),
            {"t": staff["access_ends_at"]},
        )).scalar()
        if ended:
            raise DomainError(401, "access_ended", "Staff access has ended")
    if staff["mfa_enabled"]:
        if not totp_code or not staff.get("mfa_secret_enc"):
            raise DomainError(401, "totp_required", "A TOTP code is required", {"mfa_required": True})
        secret = decrypt_field(staff["mfa_secret_enc"])
        if not verify_totp(secret, totp_code):
            raise DomainError(401, "invalid_totp", "The TOTP code is incorrect")
    session_id = new_uuid()
    await repo.create_session(handle, session_id, str(staff["id"]), handle.ctx.ip, handle.ctx.user_agent)
    await repo.touch_staff_active(handle, str(staff["id"]))
    perms, roles = await repo.staff_permissions_and_roles(handle, str(staff["id"]))
    handle.ctx.actor_id = str(staff["id"])
    handle.ctx.actor_type = "staff"
    handle.ctx.actor_role = roles[0] if roles else None
    handle.ctx.session_id = session_id
    await bind_actor(handle)
    settings = get_settings()
    return {
        "access_token": create_token(
            str(staff["id"]), "staff_access", role=roles[0] if roles else None,
            session_id=session_id, expires_minutes=settings.JWT_ACCESS_MINUTES,
        ),
        "refresh_token": create_token(str(staff["id"]), "staff_refresh", session_id=session_id, expires_days=settings.JWT_REFRESH_DAYS),
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_MINUTES * 60,
        "staff": _staff_profile(staff, roles, perms),
    }


async def authenticate_invite(handle: TxHandle, invite_token: str) -> dict:
    row = await repo.find_staff_by_invite_hash(handle, sha256_hex(invite_token))
    if row is None or row["status"] != "invited":
        raise DomainError(400, "invalid_invite", "Invitation is not valid or has already been used")
    if row["invite_expires_at"] is not None and row["invite_expires_at"] < datetime.now(timezone.utc):
        raise DomainError(410, "invite_expired", "Invitation has expired; ask an administrator for a new one")
    handle.ctx.actor_id = str(row["id"])
    handle.ctx.actor_type = "staff"
    await bind_actor(handle)
    await repo.activate_invited(handle, str(row["id"]))
    return {"status": "active", "email": row["email"], "next": "login"}


async def refresh(handle: TxHandle, refresh_token: str) -> dict:
    _require_legacy_auth()
    payload = decode_token(refresh_token, "staff_refresh")
    if is_revoked(payload.get("jti")):
        raise DomainError(401, "invalid_token", "Refresh token has been revoked")
    sid = payload.get("sid")
    if not sid:
        raise DomainError(401, "invalid_token", "Refresh token has no session")
    session = await repo.session_view(handle, sid)
    if session is None or session["status"] != "active" or session["staff_id"] != payload["sub"]:
        raise DomainError(401, "session_revoked", "Session is no longer active")
    perms, roles = await repo.staff_permissions_and_roles(handle, str(session["staff_id"]))
    revoke_jti(payload.get("jti"))
    settings = get_settings()
    return {
        "access_token": create_token(
            str(session["staff_id"]), "staff_access", role=roles[0] if roles else None,
            session_id=sid, expires_minutes=settings.JWT_ACCESS_MINUTES,
        ),
        "refresh_token": create_token(str(session["staff_id"]), "staff_refresh", session_id=sid, expires_days=settings.JWT_REFRESH_DAYS),
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_MINUTES * 60,
    }


async def logout(handle: TxHandle) -> dict:
    if handle.extra.get("oidc_claims") is not None:
        return {"logged_out": True}
    await repo.revoke_session(handle, handle.staff["staff_id"], handle.staff["session_id"], handle.ctx.actor_id)
    return {"logged_out": True}


async def me(handle: TxHandle) -> dict:
    return _staff_profile(handle.staff, handle.staff["roles"], sorted(handle.staff["permissions"]))


async def mfa_enroll(handle: TxHandle) -> dict:
    _require_legacy_auth()
    staff = await repo.find_staff_by_id(handle, handle.ctx.actor_id)
    if staff["mfa_enabled"]:
        raise DomainError(409, "mfa_already_enabled", "MFA is already enabled for this account")
    secret = generate_totp_secret()
    await repo.store_mfa_secret(handle, handle.ctx.actor_id, encrypt_field(secret))
    return {"secret": secret, "otpauth_uri": totp_uri(secret, staff["email"]), "next": "verify"}


async def mfa_verify(handle: TxHandle, code: str) -> dict:
    _require_legacy_auth()
    staff = await repo.find_staff_by_id(handle, handle.ctx.actor_id, with_secret=True)
    if not staff.get("mfa_secret_enc"):
        raise DomainError(409, "mfa_not_enrolled", "Enrol MFA before verifying a code")
    if not verify_totp(decrypt_field(staff["mfa_secret_enc"]), code):
        raise DomainError(422, "invalid_totp", "The TOTP code is incorrect")
    await repo.enable_mfa(handle, handle.ctx.actor_id)
    return {"mfa_enabled": True}


async def list_sessions(handle: TxHandle) -> list[dict]:
    return await repo.list_sessions(handle, handle.ctx.actor_id, handle.ctx.session_id)


async def revoke_session(handle: TxHandle, session_id: str) -> dict:
    if not await repo.revoke_session(handle, handle.ctx.actor_id, session_id, handle.ctx.actor_id):
        raise DomainError(404, "not_found", "Session not found")
    return {"revoked": True, "id": session_id}
