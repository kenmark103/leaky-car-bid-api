from sqlalchemy import text

from app.core.deps import TxHandle

STAFF_SAFE_COLUMNS = (
    "id, full_name, email, mobile_e164, status, mfa_enabled, invited_by, invited_at, invite_expires_at, "
    "activated_at, access_ends_at, deactivate_at, deactivated_at, deactivated_by, deactivation_reason, "
    "last_active_at, created_at, updated_at, row_version, oidc_issuer, oidc_subject"
)


async def find_staff_by_email(handle: TxHandle, email: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {STAFF_SAFE_COLUMNS}, mfa_secret_enc FROM lb.staff_users WHERE email = :email"),
            {"email": email},
        )
    ).mappings().first()
    return dict(row) if row else None


async def find_staff_by_id(handle: TxHandle, staff_id: str, with_secret: bool = False) -> dict | None:
    extra = ", mfa_secret_enc" if with_secret else ""
    row = (
        await handle.conn.execute(
            text(f"SELECT {STAFF_SAFE_COLUMNS}{extra} FROM lb.staff_users WHERE id = :id"),
            {"id": staff_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def find_staff_by_invite_hash(handle: TxHandle, invite_hash: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {STAFF_SAFE_COLUMNS} FROM lb.staff_users WHERE invite_token_hash = :h"),
            {"h": invite_hash},
        )
    ).mappings().first()
    return dict(row) if row else None


async def staff_permissions_and_roles(handle: TxHandle, staff_id: str) -> tuple[list[str], list[str]]:
    roles = (
        await handle.conn.execute(
            text(
                "SELECT r.code FROM lb.staff_roles sr JOIN lb.roles r ON r.id = sr.role_id "
                "WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL ORDER BY r.id"
            ),
            {"staff_id": staff_id},
        )
    ).scalars().all()
    perms = (
        await handle.conn.execute(
            text(
                "SELECT DISTINCT p.code FROM lb.staff_roles sr "
                "JOIN lb.role_permissions rp ON rp.role_id = sr.role_id "
                "JOIN lb.permissions p ON p.id = rp.permission_id "
                "WHERE sr.staff_id = :staff_id AND sr.revoked_at IS NULL ORDER BY p.code"
            ),
            {"staff_id": staff_id},
        )
    ).scalars().all()
    return list(perms), list(roles)


async def create_session(handle: TxHandle, session_id: str, staff_id: str, ip: str | None, user_agent: str | None) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.staff_sessions (id, staff_id, ip, user_agent, started_at, last_seen_at) "
                "VALUES (:id, :staff_id, CAST(:ip AS inet), :user_agent, now(), now()) "
                "RETURNING id, staff_id, ip, user_agent, started_at, last_seen_at, revoked_at"
            ),
            {"id": session_id, "staff_id": staff_id, "ip": ip, "user_agent": user_agent},
        )
    ).mappings().one()
    return dict(row)


async def touch_staff_active(handle: TxHandle, staff_id: str) -> None:
    await handle.conn.execute(text("UPDATE lb.staff_users SET last_active_at = now() WHERE id = :id"), {"id": staff_id})


async def activate_invited(handle: TxHandle, staff_id: str) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.staff_users SET status = 'active', activated_at = now(), invite_token_hash = NULL, "
            "invite_expires_at = NULL WHERE id = :id AND status = 'invited'"
        ),
        {"id": staff_id},
    )


async def store_mfa_secret(handle: TxHandle, staff_id: str, secret_enc: bytes) -> None:
    await handle.conn.execute(
        text("UPDATE lb.staff_users SET mfa_secret_enc = :secret, mfa_enabled = false WHERE id = :id"),
        {"id": staff_id, "secret": secret_enc},
    )


async def enable_mfa(handle: TxHandle, staff_id: str) -> None:
    await handle.conn.execute(text("UPDATE lb.staff_users SET mfa_enabled = true WHERE id = :id"), {"id": staff_id})


async def session_view(handle: TxHandle, session_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "SELECT s.id, s.staff_id, s.ip, s.user_agent, s.started_at, s.last_seen_at, s.revoked_at, "
                "u.full_name, u.email, u.mobile_e164, u.status, u.mfa_enabled, u.access_ends_at "
                "FROM lb.staff_sessions s JOIN lb.staff_users u ON u.id = s.staff_id "
                "WHERE s.id = :sid AND s.revoked_at IS NULL"
            ),
            {"sid": session_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def list_sessions(handle: TxHandle, staff_id: str, current_sid: str | None) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                "SELECT id, ip::text AS ip, user_agent, started_at, last_seen_at, revoked_at "
                "FROM lb.staff_sessions WHERE staff_id = :staff_id ORDER BY started_at DESC LIMIT 100"
            ),
            {"staff_id": staff_id},
        )
    ).mappings().all()
    return [{**dict(r), "current": str(r["id"]) == str(current_sid)} for r in rows]


async def revoke_session(handle: TxHandle, staff_id: str, session_id: str, actor_id: str) -> bool:
    res = await handle.conn.execute(
        text(
            "UPDATE lb.staff_sessions SET revoked_at = now(), revoked_by = :actor "
            "WHERE id = :sid AND staff_id = :staff_id AND revoked_at IS NULL"
        ),
        {"sid": session_id, "staff_id": staff_id, "actor": actor_id},
    )
    return res.rowcount > 0
