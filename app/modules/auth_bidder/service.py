from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.modules.auth_bidder import repo


def _profile(row: dict) -> dict:
    return {k: row.get(k) for k in (
        "id", "bidder_number", "kind", "full_name", "email", "mobile_e164", "mobile_verified_at",
        "id_type", "id_last4", "id_country", "status", "last_sign_in_at", "created_at", "row_version",
        "company_name", "kra_pin", "registration_no", "authorised_person_role",
        "suspended_at", "suspension_reason", "closed_at", "close_reason",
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
