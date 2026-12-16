import json

from sqlalchemy import text

from app.core.deps import TxHandle, accessible_yard_ids, assert_yard_access, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.approvals import repo


async def _assert_subject_scope(handle: TxHandle, subject_type: str | None, subject_id: str) -> None:
    if subject_type == "listing":
        row = (await handle.conn.execute(text("SELECT yard_id FROM lb.listings WHERE id = CAST(:id AS uuid)"), {"id": subject_id})).mappings().first()
    elif subject_type == "reserve_change":
        row = (await handle.conn.execute(text("SELECT l.yard_id FROM lb.reserve_changes r JOIN lb.listings l ON l.id = r.listing_id WHERE r.id = CAST(:id AS uuid)"), {"id": subject_id})).mappings().first()
    else:
        return
    if row is None:
        raise DomainError(404, "not_found", "Approval subject not found")
    await assert_yard_access(handle, str(row["yard_id"]))


async def list_types(handle: TxHandle) -> list[dict]:
    return await repo.list_types(handle)


async def list_requests(handle: TxHandle, page: PageParams, scope: str, status: str | None, type_code: str | None) -> dict:
    return await repo.list_requests(handle, page, handle.ctx.actor_id, scope, status, type_code, await accessible_yard_ids(handle))


async def get_request(handle: TxHandle, request_id: str) -> dict:
    if not is_uuid(request_id):
        raise DomainError(404, "not_found", "Approval request not found")
    row = await repo.get_request(handle, request_id)
    if row is None:
        raise DomainError(404, "not_found", "Approval request not found")
    await _assert_subject_scope(handle, row.get("subject_type"), str(row["subject_id"]))
    return row


async def create_request(handle: TxHandle, payload) -> dict:
    approval_type = await repo.get_type(handle, payload.type)
    if approval_type is None:
        raise DomainError(422, "invalid_value", "Unknown approval type")
    if not is_uuid(payload.subject_id):
        raise DomainError(422, "invalid_value", "subject_id must be a UUID")
    if payload.evidence_document_id is not None and not is_uuid(payload.evidence_document_id):
        raise DomainError(422, "invalid_value", "evidence_document_id must be a UUID")
    subject_type = payload.subject_type or approval_type.get("subject_table") or "approval"
    await _assert_subject_scope(handle, subject_type, payload.subject_id)
    data = {
        "type": payload.type,
        "subject_type": subject_type,
        "subject_id": payload.subject_id,
        "payload_before": json.dumps(payload.payload_after) if False else None,
        "payload_after": json.dumps(payload.payload_after) if payload.payload_after is not None else None,
        "reason": payload.reason,
        "evidence_document_id": payload.evidence_document_id,
        "requested_by": handle.ctx.actor_id,
    }
    request_id = await repo.insert_request(handle, data)
    return await get_request(handle, request_id)


async def decide(handle: TxHandle, request_id: str, decision: str, note: str | None) -> dict:
    existing = await get_request(handle, request_id)
    if existing["status"] != "pending":
        raise DomainError(409, "approval_closed", f"Approval request is already {existing['status']}")
    if str(existing["requested_by"]) == str(handle.ctx.actor_id):
        raise DomainError(403, "self_approval_forbidden", "Nobody can approve their own request")
    approval_type = existing.get("approval_type") or {}
    perms = (handle.staff or {}).get("permissions", set())
    if approval_type.get("approver_permission") not in perms:
        raise DomainError(403, "approver_not_allowed", "Your role is not allowed to decide this approval type")
    await repo.add_step(handle, request_id, handle.ctx.actor_id, decision, note)
    return await get_request(handle, request_id)


async def withdraw(handle: TxHandle, request_id: str) -> dict:
    existing = await get_request(handle, request_id)
    if str(existing["requested_by"]) != str(handle.ctx.actor_id):
        raise DomainError(403, "forbidden", "Only the requester can withdraw an approval request")
    if existing["status"] != "pending":
        raise DomainError(409, "approval_closed", f"Approval request is already {existing['status']}")
    row = await repo.withdraw_request(handle, request_id)
    if row is None:
        raise DomainError(409, "approval_closed", "Approval request is no longer pending")
    return await get_request(handle, request_id)
