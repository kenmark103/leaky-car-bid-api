import json

from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

REQUEST_COLS = (
    "id, type, subject_type, subject_id, payload_before, payload_after, reason, evidence_document_id, "
    "requested_by, requested_at, required_approvals, status, decided_at, expires_at, consumed_at, "
    "created_at, updated_at, row_version"
)


async def get_type(handle: TxHandle, code: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "SELECT t.code, t.required_approvals, t.approver_permission_id, p.code AS approver_permission, "
            "t.max_age_hours, t.description, t.subject_table, t.bound_columns "
            "FROM lb.approval_types t JOIN lb.permissions p ON p.id = t.approver_permission_id WHERE t.code = :code"
        ),
        {"code": code},
    )).mappings().first()
    return dict(row) if row else None


async def list_types(handle: TxHandle) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT t.code, t.required_approvals, t.approver_permission_id, p.code AS approver_permission, "
            "t.max_age_hours, t.description, t.subject_table, t.bound_columns "
            "FROM lb.approval_types t JOIN lb.permissions p ON p.id = t.approver_permission_id ORDER BY t.code"
        )
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_requests(handle: TxHandle, page: PageParams, staff_id: str, scope: str, status: str | None, type_code: str | None, allowed_yard_ids: list[str] | None = None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset, "staff_id": staff_id}
    if scope == "mine":
        where.append("requested_by = :staff_id")
    elif scope == "waiting":
        where.append(
            "status = 'pending' AND requested_by <> :staff_id AND EXISTS ("
            "SELECT 1 FROM lb.approval_types t JOIN lb.staff_roles sr ON sr.staff_id = :staff_id AND sr.revoked_at IS NULL "
            "JOIN lb.role_permissions rp ON rp.role_id = sr.role_id AND rp.permission_id = t.approver_permission_id "
            "WHERE t.code = approval_requests.type) AND NOT EXISTS ("
            "SELECT 1 FROM lb.approval_steps s WHERE s.request_id = approval_requests.id AND s.approver_id = :staff_id)"
        )
    if status:
        where.append("status = :status")
        params["status"] = status
    if type_code:
        where.append("type = :type_code")
        params["type_code"] = type_code
    if allowed_yard_ids is not None:
        where.append(
            "(subject_type NOT IN ('listing', 'reserve_change') OR EXISTS ("
            "SELECT 1 FROM lb.listings l WHERE "
            "(subject_type = 'listing' AND l.id = approval_requests.subject_id) OR "
            "(subject_type = 'reserve_change' AND l.id = ("
            "SELECT r.listing_id FROM lb.reserve_changes r WHERE r.id = approval_requests.subject_id))"
            ") AND l.yard_id = ANY(CAST(:allowed_yard_ids AS uuid[])))"
        )
        params["allowed_yard_ids"] = allowed_yard_ids
    rows = (await handle.conn.execute(
        text(f"SELECT {REQUEST_COLS} FROM lb.approval_requests WHERE " + " AND ".join(where) + " ORDER BY requested_at DESC, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    result = paginate([dict(r) for r in rows], page)
    for item in result["items"]:
        item["steps"] = await list_steps(handle, str(item["id"]))
    return result


async def get_request(handle: TxHandle, request_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {REQUEST_COLS} FROM lb.approval_requests WHERE id = :id"), {"id": request_id}
    )).mappings().first()
    if not row:
        return None
    request = dict(row)
    request["steps"] = await list_steps(handle, request_id)
    request["approval_type"] = await get_type(handle, request["type"])
    return request


async def list_steps(handle: TxHandle, request_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT s.id, s.request_id, s.step_no, s.approver_id, u.full_name AS approver_name, s.decision, s.note, s.decided_at "
            "FROM lb.approval_steps s JOIN lb.staff_users u ON u.id = s.approver_id "
            "WHERE s.request_id = :id ORDER BY s.step_no"
        ),
        {"id": request_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def insert_request(handle: TxHandle, data: dict) -> str:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.approval_requests (type, subject_type, subject_id, payload_before, payload_after, reason, "
            "evidence_document_id, requested_by, requested_at) VALUES (:type, :subject_type, :subject_id, "
            "CAST(:payload_before AS jsonb), CAST(:payload_after AS jsonb), :reason, CAST(:evidence_document_id AS uuid), "
            ":requested_by, now()) RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def add_step(handle: TxHandle, request_id: str, approver_id: str, decision: str, note: str | None) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.approval_steps (request_id, step_no, approver_id, decision, note, decided_at) "
            "SELECT :request_id, coalesce(max(step_no), 0) + 1, :approver_id, :decision, :note, now() "
            "FROM lb.approval_steps WHERE request_id = :request_id RETURNING id, request_id, step_no, approver_id, decision, note, decided_at"
        ),
        {"request_id": request_id, "approver_id": approver_id, "decision": decision, "note": note},
    )).mappings().one()
    return dict(row)


async def withdraw_request(handle: TxHandle, request_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"UPDATE lb.approval_requests SET status = 'withdrawn', decided_at = now() "
            f"WHERE id = :id AND status = 'pending' RETURNING {REQUEST_COLS}"
        ),
        {"id": request_id},
    )).mappings().first()
    return dict(row) if row else None
