from sqlalchemy import text

from app.core.deps import TxHandle

BIDDER_PUBLIC_COLUMNS = (
    "b.id, b.bidder_number, b.kind, b.full_name, b.email, b.mobile_e164, b.mobile_verified_at, "
    "b.id_type, b.id_last4, b.id_country, b.status, b.suspended_at, b.suspension_reason, "
    "b.closed_at, b.close_reason, b.last_sign_in_at, b.created_at, b.updated_at, b.row_version"
)


async def get_bidder_with_company(handle: TxHandle, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"SELECT {BIDDER_PUBLIC_COLUMNS}, c.company_name, c.kra_pin, c.registration_no, c.authorised_person_role, c.verified_at "
                "FROM lb.bidders b LEFT JOIN lb.bidder_companies c ON c.bidder_id = b.id WHERE b.id = :id"
            ),
            {"id": bidder_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def list_devices(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                "SELECT id, user_agent, first_seen_at, last_seen_at, trusted_at, revoked_at "
                "FROM lb.bidder_devices WHERE bidder_id = :bidder_id ORDER BY first_seen_at DESC"
            ),
            {"bidder_id": bidder_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def revoke_device(handle: TxHandle, bidder_id: str, device_id: str) -> bool:
    res = await handle.conn.execute(
        text(
            "UPDATE lb.bidder_devices SET revoked_at = now() "
            "WHERE id = :id AND bidder_id = :bidder_id AND revoked_at IS NULL"
        ),
        {"id": device_id, "bidder_id": bidder_id},
    )
    return res.rowcount > 0


async def update_profile(handle: TxHandle, bidder_id: str, full_name: str | None, email: str | None) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.bidders SET full_name = coalesce(:full_name, full_name), email = coalesce(:email, email) "
            "WHERE id = :id"
        ),
        {"id": bidder_id, "full_name": full_name, "email": email},
    )
