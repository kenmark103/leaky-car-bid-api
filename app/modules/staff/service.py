from app.core.config import get_settings
from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid, new_uuid
from app.core.pagination import PageParams
from app.core.security import generate_token_urlsafe, sha256_hex
from app.integrations.sms import get_sms
from app.modules.staff import repo


async def invite(handle: TxHandle, payload) -> dict:
    staff_id = new_uuid()
    invite_token = generate_token_urlsafe(24)
    row = await repo.insert_invited(handle, staff_id, payload, sha256_hex(invite_token), handle.ctx.actor_id)
    await get_sms().send(
        payload.mobile_e164,
        f"You are invited to LeakeyBid staff. Activation token: {invite_token} (expires in 72 hours).",
    )
    body = {**row, "invite_token": invite_token}
    if not get_settings().is_dev:
        body.pop("invite_token", None)
    return body


async def list_staff(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    return await repo.list_staff(handle, page, q, status)


async def get_staff(handle: TxHandle, staff_id: str) -> dict:
    if not is_uuid(staff_id):
        raise DomainError(404, "not_found", "Staff member not found")
    row = await repo.get_staff(handle, staff_id)
    if row is None:
        raise DomainError(404, "not_found", "Staff member not found")
    return row


async def change_role(handle: TxHandle, staff_id: str, payload) -> dict:
    if not is_uuid(staff_id):
        raise DomainError(404, "not_found", "Staff member not found")
    target = await repo.get_staff(handle, staff_id)
    if target is None:
        raise DomainError(404, "not_found", "Staff member not found")
    if target["status"] == "deactivated":
        raise DomainError(409, "staff_deactivated", "Reactivate the staff member before changing roles")
    role = await repo.find_role(handle, payload.role_code)
    if role is None:
        raise DomainError(422, "invalid_value", "Unknown role code")
    if await repo.has_active_role(handle, staff_id, role["id"]):
        raise DomainError(409, "already_exists", "Staff member already has this role")
    staff_role_id = payload.staff_role_id or new_uuid()
    if not is_uuid(staff_role_id):
        raise DomainError(422, "invalid_value", "staff_role_id must be a UUID")
    if payload.approval_id and not is_uuid(payload.approval_id):
        raise DomainError(422, "invalid_value", "approval_id must be a UUID")
    if payload.approval_id:
        handle.ctx.approval_id = payload.approval_id
        from app.core.deps import bind_actor
        await bind_actor(handle)
    return await repo.add_role(
        handle, staff_role_id, staff_id, role["id"], payload.reason, handle.ctx.actor_id, payload.approval_id
    )


async def revoke_role(handle: TxHandle, staff_id: str, role_code: str, reason: str) -> dict:
    if not is_uuid(staff_id):
        raise DomainError(404, "not_found", "Staff member not found")
    role = await repo.find_role(handle, role_code)
    if role is None:
        raise DomainError(422, "invalid_value", "Unknown role code")
    if role["code"] == "admin" and staff_id == handle.ctx.actor_id and await repo.count_active_admins(handle) <= 1:
        raise DomainError(409, "last_admin", "Cannot remove the last active administrator")
    handle.ctx.reason = reason
    from app.core.deps import bind_actor
    await bind_actor(handle)
    row = await repo.revoke_role(handle, staff_id, role["id"], reason, handle.ctx.actor_id)
    if row is None:
        raise DomainError(404, "not_found", "Active role assignment not found")
    return row


async def assign_yards(handle: TxHandle, staff_id: str, yard_ids: list[str]) -> dict:
    if not is_uuid(staff_id):
        raise DomainError(404, "not_found", "Staff member not found")
    if await repo.get_staff(handle, staff_id) is None:
        raise DomainError(404, "not_found", "Staff member not found")
    unique_ids = list(dict.fromkeys(yard_ids))
    for yard_id in unique_ids:
        if not is_uuid(yard_id):
            raise DomainError(422, "invalid_value", "yard_ids must contain UUIDs")
    found = await repo.existing_yards(handle, unique_ids)
    missing = [y for y in unique_ids if y not in found]
    if missing:
        raise DomainError(422, "invalid_reference", "One or more yards do not exist", {"missing": missing})
    await repo.set_yards(handle, staff_id, unique_ids, handle.ctx.actor_id)
    return {"staff_id": staff_id, "yard_ids": unique_ids}


async def deactivate(handle: TxHandle, staff_id: str, reason: str) -> dict:
    if not is_uuid(staff_id):
        raise DomainError(404, "not_found", "Staff member not found")
    if staff_id == handle.ctx.actor_id:
        raise DomainError(409, "cannot_deactivate_self", "You cannot deactivate your own account")
    target = await repo.get_staff(handle, staff_id)
    if target is None:
        raise DomainError(404, "not_found", "Staff member not found")
    is_admin = any(r["role_code"] == "admin" and r["revoked_at"] is None for r in target["roles"])
    if is_admin and await repo.count_active_admins(handle) <= 1:
        raise DomainError(409, "last_admin", "Cannot deactivate the last active administrator")
    handle.ctx.reason = reason
    from app.core.deps import bind_actor
    await bind_actor(handle)
    row = await repo.deactivate(handle, staff_id, reason, handle.ctx.actor_id)
    if row is None:
        raise DomainError(409, "already_deactivated", "Staff member is already deactivated")
    return row


async def list_roles(handle: TxHandle) -> list[dict]:
    return await repo.list_roles(handle)
