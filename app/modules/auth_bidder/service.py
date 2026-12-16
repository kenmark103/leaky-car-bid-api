from app.core.config import get_settings
from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.security import (
    create_token,
    decode_token,
    encrypt_field,
    hash_id_number,
    is_revoked,
    new_otp,
    revoke_jti,
    sha256_hex,
)
from app.integrations.sms import get_sms
from app.modules.auth_bidder import repo


def _require_api_otp_disabled() -> None:
    if get_settings().KEYCLOAK_BIDDER_PHONE_ENABLED:
        raise DomainError(410, "keycloak_required", "Bidder phone verification is handled by Keycloak")


def _profile(row: dict) -> dict:
    return {k: row.get(k) for k in (
        "id", "bidder_number", "kind", "full_name", "email", "mobile_e164", "mobile_verified_at",
        "id_type", "id_last4", "id_country", "status", "last_sign_in_at", "created_at", "row_version",
        "company_name", "kra_pin", "registration_no", "authorised_person_role",
        "suspended_at", "suspension_reason", "closed_at", "close_reason",
    ) if k in row}


def _tokens(bidder_id: str) -> dict:
    settings = get_settings()
    return {
        "access_token": create_token(bidder_id, "bidder_access", expires_minutes=settings.JWT_ACCESS_MINUTES),
        "refresh_token": create_token(bidder_id, "bidder_refresh", expires_days=settings.JWT_REFRESH_DAYS),
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_MINUTES * 60,
    }


async def register(handle: TxHandle, payload) -> dict:
    _require_api_otp_disabled()
    bidder_number = await repo.next_bidder_number(handle)
    normalized_id = "".join(payload.id_number.split()).upper()
    data = {
        "bidder_number": bidder_number,
        "kind": payload.kind,
        "full_name": payload.full_name.strip(),
        "email": str(payload.email).lower() if payload.email else None,
        "mobile_e164": payload.mobile_e164,
        "id_type": payload.id_type,
        "id_number_enc": encrypt_field(normalized_id),
        "id_number_hash": hash_id_number(normalized_id),
        "id_last4": normalized_id[-4:],
        "id_country": (payload.id_country or ("KE" if payload.id_type == "national_id" else None)),
    }
    bidder = await repo.insert_bidder(handle, data)
    if payload.kind == "company":
        await repo.insert_company(
            handle, bidder["id"], payload.company_name, payload.kra_pin.upper(),
            payload.registration_no, payload.authorised_person_role,
        )
    code = new_otp()
    otp_id = await repo.issue_otp(handle, payload.mobile_e164, "register", str(bidder["id"]), code)
    await get_sms().send(payload.mobile_e164, f"Your LeakeyBid verification code is {code}. It expires in 5 minutes.")
    body = {
        "bidder_id": str(bidder["id"]),
        "bidder_number": bidder["bidder_number"],
        "mobile_e164": payload.mobile_e164,
        "otp_challenge_id": otp_id,
        "expires_in_seconds": 300,
        "next": "verify_otp",
    }
    if get_settings().is_dev:
        body["dev_code"] = code
    return body


async def request_otp(handle: TxHandle, payload) -> dict:
    _require_api_otp_disabled()
    bidder = await repo.find_bidder_by_mobile(handle, payload.mobile_e164)
    if bidder is None:
        return {"otp_challenge_id": None, "mobile_e164": payload.mobile_e164, "expires_in_seconds": 300, "dev_code": None}
    if bidder["status"] == "suspended":
        raise DomainError(403, "bidder_suspended", "This bidder account is suspended")
    if bidder["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is closed")
    code = new_otp()
    otp_id = await repo.issue_otp(handle, payload.mobile_e164, "new_device", str(bidder["id"]), code)
    await get_sms().send(payload.mobile_e164, f"Your LeakeyBid sign-in code is {code}. It expires in 5 minutes.")
    body = {
        "otp_challenge_id": otp_id,
        "mobile_e164": payload.mobile_e164,
        "expires_in_seconds": 300,
    }
    if get_settings().is_dev:
        body["dev_code"] = code
    return body


async def verify_otp(handle: TxHandle, payload) -> dict:
    _require_api_otp_disabled()
    ctx = await repo.otp_context(handle, payload.otp_challenge_id)
    if ctx is None:
        raise DomainError(422, "invalid_otp", "Sign-in code is not valid")
    if ctx["mobile_e164"] != payload.mobile_e164:
        raise DomainError(422, "otp_mismatch", "Sign-in code was issued for a different mobile number")
    result = await repo.verify_otp(handle, payload.otp_challenge_id, payload.code)
    if result == "wrong_code":
        raise DomainError(422, "invalid_otp", "The code is incorrect")
    if result == "expired":
        raise DomainError(422, "otp_expired", "The code has expired; request a new one")
    if result == "locked":
        raise DomainError(429, "otp_locked", "Too many wrong attempts; request a new code")
    if result == "already_used":
        raise DomainError(409, "otp_already_used", "This code has already been used")
    if result != "ok":
        raise DomainError(422, "invalid_otp", "Sign-in code is not valid")
    bidder = await repo.find_bidder_by_mobile(handle, payload.mobile_e164)
    if bidder is None or (ctx["bidder_id"] and str(ctx["bidder_id"]) != str(bidder["id"])):
        raise DomainError(422, "invalid_otp", "Sign-in code is not valid")
    if bidder["status"] == "suspended":
        raise DomainError(403, "bidder_suspended", "This bidder account is suspended")
    if bidder["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is closed")
    await repo.touch_last_sign_in(handle, str(bidder["id"]))
    device_source = payload.device_id or handle.ctx.user_agent or "web"
    device_hash = sha256_hex(f"device:{device_source}")
    await repo.upsert_device(handle, str(bidder["id"]), device_hash, handle.ctx.user_agent)
    full = await repo.get_bidder_with_company(handle, str(bidder["id"]))
    return {**_tokens(str(bidder["id"])), "bidder": _profile(full)}


async def refresh(handle: TxHandle, refresh_token: str) -> dict:
    payload = decode_token(refresh_token, "bidder_refresh")
    if is_revoked(payload.get("jti")):
        raise DomainError(401, "invalid_token", "Refresh token has been revoked")
    bidder = await repo.find_bidder_by_id(handle, payload["sub"])
    if bidder is None:
        raise DomainError(401, "invalid_token", "Bidder not found")
    if bidder["status"] == "suspended":
        raise DomainError(403, "bidder_suspended", "This bidder account is suspended")
    if bidder["status"] != "active":
        raise DomainError(403, "bidder_closed", "This bidder account is closed")
    revoke_jti(payload.get("jti"))
    return _tokens(str(bidder["id"]))


async def logout(refresh_token: str | None, access_token: str | None) -> dict:
    for token, typ in ((refresh_token, "bidder_refresh"), (access_token, "bidder_access")):
        if token:
            try:
                payload = decode_token(token, typ)
                revoke_jti(payload.get("jti"))
            except DomainError:
                pass
    return {"logged_out": True}


async def profile(handle: TxHandle) -> dict:
    row = await repo.get_bidder_with_company(handle, str(handle.bidder["id"]))
    return _profile(row)


async def update_profile(handle: TxHandle, payload) -> dict:
    await repo.update_profile(
        handle, str(handle.bidder["id"]), payload.full_name.strip() if payload.full_name else None,
        str(payload.email).lower() if payload.email else None,
    )
    row = await repo.get_bidder_with_company(handle, str(handle.bidder["id"]))
    return _profile(row)


async def list_devices(handle: TxHandle) -> list[dict]:
    return await repo.list_devices(handle, str(handle.bidder["id"]))


async def revoke_device(handle: TxHandle, device_id: str) -> dict:
    if not await repo.revoke_device(handle, str(handle.bidder["id"]), device_id):
        raise DomainError(404, "not_found", "Device not found")
    return {"revoked": True, "id": device_id}
