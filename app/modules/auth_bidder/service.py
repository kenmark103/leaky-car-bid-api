from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.modules.auth_bidder import repo


def _profile(row: dict) -> dict:
    return {k: row.get(k) for k in (
        "id", "bidder_number", "kind", "full_name", "email", "mobile_e164", "mobile_verified_at",
        "id_type", "id_last4", "id_country", "status", "last_sign_in_at", "created_at", "row_version",
        "company_name", "kra_pin", "registration_no", "authorised_person_role",
        "suspended_at", "suspension_reason", "closed_at", "close_reason",
        "onboarding_step",
    ) if k in row}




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


async def onboarding(handle: TxHandle, payload) -> dict:
    from sqlalchemy import text

    from app.core.security import encrypt_field, hash_id_number

    if payload.accept_terms_version_id and payload.displayed_terms_version_id != payload.accept_terms_version_id:
        raise DomainError(409, "terms_changed", "Refresh and review the current terms before accepting")
    normalized = "".join(payload.id_number.split()).upper() if payload.id_number else None
    data = {
        "kind": payload.kind, "full_name": payload.full_name.strip() if payload.full_name else None,
        "email": str(payload.email).lower() if payload.email else None, "id_type": payload.id_type,
        "enc": encrypt_field(normalized) if normalized else None, "hash": hash_id_number(normalized) if normalized else None,
        "last4": normalized[-4:] if normalized else None, "country": payload.id_country.upper() if payload.id_country else None,
        "company_name": payload.company_name.strip() if payload.company_name else None, "kra_pin": payload.kra_pin.upper() if payload.kra_pin else None,
        "registration_no": payload.registration_no, "authorised_person_role": payload.authorised_person_role,
        "displayed_terms_version_id": str(payload.displayed_terms_version_id) if payload.displayed_terms_version_id else None,
    }
    try:
        if handle.bidder and not handle.extra.get("oidc_issuer"):
            bidder_id = str(handle.bidder["id"])
            if payload.accept_terms_version_id:
                current = (await handle.conn.execute(text(
                    "SELECT id FROM lb.terms_versions WHERE status = 'published' AND (effective_from IS NULL OR effective_from <= current_date) ORDER BY version_no DESC LIMIT 1"
                ))).scalar()
                if str(current) != str(payload.accept_terms_version_id):
                    raise DomainError(409, "terms_changed", "Refresh and review the current terms before accepting")
                await handle.conn.execute(text(
                    "INSERT INTO lb.terms_acceptances (bidder_id, terms_version_id, accepted_at) VALUES (:bid, :terms, now()) ON CONFLICT DO NOTHING"
                ), {"bid": bidder_id, "terms": str(payload.accept_terms_version_id)})
            await repo.complete_existing_onboarding(handle, bidder_id, data)
        else:
            bidder_id = str((await handle.conn.execute(text(
                "SELECT lb.api_onboard_bidder(CAST(:issuer AS text), CAST(:subject AS text), CAST(:mobile AS text), CAST(:kind AS text), CAST(:full_name AS text), CAST(:email AS citext), CAST(:id_type AS text), CAST(:enc AS bytea), CAST(:hash AS text), CAST(:last4 AS text), CAST(:country AS text), CAST(:company_name AS text), CAST(:kra_pin AS text), CAST(:registration_no AS text), CAST(:role AS text), CAST(:displayed AS uuid), CAST(:accept AS uuid))"
            ), {"issuer": handle.extra["oidc_issuer"], "subject": handle.extra["oidc_subject"], "mobile": handle.extra["verified_mobile"], "kind": payload.kind, **data, "role": payload.authorised_person_role, "displayed": data["displayed_terms_version_id"], "accept": str(payload.accept_terms_version_id) if payload.accept_terms_version_id else None})).scalar())
        row = await repo.get_bidder_with_company(handle, bidder_id)
        return _profile(row)
    except DomainError:
        raise
    except Exception as exc:
        raise DomainError(409, "onboarding_conflict", "Onboarding could not be saved; refresh and retry") from exc
