from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

SAFE = (
    "id, full_name, email, mobile_e164, status, mfa_enabled, invited_by, invited_at, invite_expires_at, "
    "activated_at, access_ends_at, deactivate_at, deactivated_at, deactivated_by, deactivation_reason, "
    "last_active_at, created_at, updated_at, row_version"
)


async def insert_invited(handle: TxHandle, staff_id: str, payload, invite_hash: str, invited_by: str) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.staff_users (id, full_name, email, mobile_e164, status, invited_by, invited_at, "
                "invite_token_hash, invite_expires_at) "
                "VALUES (:id, :full_name, :email, :mobile_e164, 'invited', :invited_by, now(), :invite_hash, "
                "now() + interval '72 hours') RETURNING " + SAFE
            ),
            {
                "id": staff_id, "full_name": payload.full_name.strip(), "email": str(payload.email).lower(),
                "mobile_e164": payload.mobile_e164, "invited_by": invited_by, "invite_hash": invite_hash,
            },
        )
    ).mappings().one()
    return dict(row)


async def list_staff(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if q:
        where.append("(u.full_name ILIKE :q OR u.email::text ILIKE :q OR u.mobile_e164 ILIKE :q)")
        params["q"] = f"%{q}%"
    if status:
        where.append("u.status = :status")
        params["status"] = status
    sql = (
        "SELECT u.id, u.full_name, u.email, u.mobile_e164, u.status, u.mfa_enabled, u.invited_at, u.activated_at, "
        "u.deactivated_at, u.last_active_at, u.created_at, u.row_version, "
        "coalesce((SELECT array_agg(r.code ORDER BY r.id) FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id "
        "WHERE sr.staff_id = u.id AND sr.revoked_at IS NULL), '{}') AS roles, "
        "coalesce((SELECT array_agg(sy.yard_id::text ORDER BY sy.yard_id) FROM lb.staff_yards sy WHERE sy.staff_id = u.id), '{}') AS yard_ids "
        "FROM lb.staff_users u WHERE " + " AND ".join(where) + " ORDER BY u.created_at DESC, u.id LIMIT :limit OFFSET :offset"
    )
    rows = (await handle.conn.execute(text(sql), params)).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_staff(handle: TxHandle, staff_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "SELECT u.id, u.full_name, u.email, u.mobile_e164, u.status, u.mfa_enabled, u.invited_by, u.invited_at, "
                "u.invite_expires_at, u.activated_at, u.access_ends_at, u.deactivated_at, u.deactivated_by, "
                "u.deactivation_reason, u.last_active_at, u.created_at, u.updated_at, u.row_version, "
                "coalesce((SELECT json_agg(json_build_object('id', sr.id, 'role_code', r.code, 'role_id', r.id, "
                "'granted_at', sr.granted_at, 'revoked_at', sr.revoked_at, 'approval_id', sr.approval_id) ORDER BY sr.granted_at) "
                "FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id WHERE sr.staff_id = u.id), '[]'::json) AS roles, "
                "coalesce((SELECT json_agg(json_build_object('yard_id', sy.yard_id, 'assigned_at', sy.assigned_at) ORDER BY sy.assigned_at) "
                "FROM lb.staff_yards sy WHERE sy.staff_id = u.id), '[]'::json) AS yards "
                "FROM lb.staff_users u WHERE u.id = :id"
            ),
            {"id": staff_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def find_role(handle: TxHandle, role_code: str) -> dict | None:
    row = (await handle.conn.execute(text("SELECT id, code, name FROM lb.roles WHERE code = :code"), {"code": role_code})).mappings().first()
    return dict(row) if row else None


async def has_active_role(handle: TxHandle, staff_id: str, role_id: int) -> bool:
    return bool((await handle.conn.execute(
        text("SELECT 1 FROM lb.staff_roles WHERE staff_id = :staff_id AND role_id = :role_id AND revoked_at IS NULL"),
        {"staff_id": staff_id, "role_id": role_id},
    )).scalar())


async def add_role(handle: TxHandle, staff_role_id: str, staff_id: str, role_id: int, reason: str | None, granted_by: str, approval_id: str | None) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.staff_roles (id, staff_id, role_id, reason, granted_by, granted_at, approval_id) "
                "VALUES (:id, :staff_id, :role_id, :reason, :granted_by, now(), :approval_id) "
                "RETURNING id, staff_id, role_id, reason, granted_by, granted_at, approval_id, revoked_at"
            ),
            {"id": staff_role_id, "staff_id": staff_id, "role_id": role_id, "reason": reason, "granted_by": granted_by, "approval_id": approval_id},
        )
    ).mappings().one()
    return dict(row)


async def revoke_role(handle: TxHandle, staff_id: str, role_id: int, reason: str, actor_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.staff_roles SET revoked_at = now(), revoked_by = :actor, revoke_reason = :reason "
                "WHERE id = (SELECT id FROM lb.staff_roles WHERE staff_id = :staff_id AND role_id = :role_id AND revoked_at IS NULL "
                "ORDER BY granted_at DESC LIMIT 1) "
                "RETURNING id, staff_id, role_id, revoked_at, revoked_by, revoke_reason"
            ),
            {"staff_id": staff_id, "role_id": role_id, "reason": reason, "actor": actor_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def count_active_admins(handle: TxHandle) -> int:
    value = (await handle.conn.execute(
        text(
            "SELECT count(DISTINCT sr.staff_id) FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id "
            "JOIN lb.staff_users u ON u.id = sr.staff_id WHERE r.code = 'admin' AND sr.revoked_at IS NULL AND u.status = 'active'"
        )
    )).scalar()
    return int(value or 0)


async def set_yards(handle: TxHandle, staff_id: str, yard_ids: list[str], actor_id: str) -> None:
    await handle.conn.execute(text("DELETE FROM lb.staff_yards WHERE staff_id = :staff_id"), {"staff_id": staff_id})
    for yard_id in yard_ids:
        await handle.conn.execute(
            text(
                "INSERT INTO lb.staff_yards (staff_id, yard_id, assigned_at, assigned_by) "
                "VALUES (:staff_id, :yard_id, now(), :actor)"
            ),
            {"staff_id": staff_id, "yard_id": yard_id, "actor": actor_id},
        )


async def existing_yards(handle: TxHandle, yard_ids: list[str]) -> list[str]:
    if not yard_ids:
        return []
    rows = (await handle.conn.execute(
        text("SELECT id::text FROM lb.yards WHERE id::text = ANY(:ids)"),
        {"ids": yard_ids},
    )).scalars().all()
    return list(rows)


async def deactivate(handle: TxHandle, staff_id: str, reason: str, actor_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.staff_users SET status = 'deactivated', deactivated_at = now(), deactivated_by = :actor, "
                "deactivation_reason = :reason, deactivate_at = now() WHERE id = :id AND status <> 'deactivated' "
                "RETURNING " + SAFE
            ),
            {"id": staff_id, "reason": reason, "actor": actor_id},
        )
    ).mappings().first()
    if row:
        await handle.conn.execute(
            text(
                "UPDATE lb.staff_sessions SET revoked_at = now(), revoked_by = coalesce(revoked_by, :actor) "
                "WHERE staff_id = :id AND revoked_at IS NULL"
            ),
            {"id": staff_id, "actor": actor_id},
        )
    return dict(row) if row else None


async def list_roles(handle: TxHandle) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT r.id, r.code, r.name, r.description, "
            "coalesce((SELECT array_agg(p.code ORDER BY p.id) FROM lb.role_permissions rp JOIN lb.permissions p ON p.id = rp.permission_id "
            "WHERE rp.role_id = r.id), '{}') AS permissions FROM lb.roles r ORDER BY r.id"
        )
    )).mappings().all()
    return [dict(r) for r in rows]
