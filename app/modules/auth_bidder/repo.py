from sqlalchemy import text

from app.core.deps import TxHandle

BIDDER_PUBLIC_COLUMNS = (
    "b.id, b.bidder_number, b.kind, b.full_name, b.email, b.mobile_e164, b.mobile_verified_at, "
    "b.id_type, b.id_last4, b.id_country, b.status, b.suspended_at, b.suspension_reason, "
    "b.closed_at, b.close_reason, b.last_sign_in_at, b.created_at, b.updated_at, b.row_version"
)


async def next_bidder_number(handle: TxHandle) -> int:
    value = (await handle.conn.execute(text("SELECT coalesce(max(bidder_number), 1000) + 1 FROM lb.bidders"))).scalar()
    return int(value)


async def insert_bidder(handle: TxHandle, data: dict) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.bidders (bidder_number, kind, full_name, email, mobile_e164, id_type, "
                "id_number_enc, id_number_hash, id_last4, id_country, status) "
                "VALUES (:bidder_number, :kind, :full_name, :email, :mobile_e164, :id_type, "
                ":id_number_enc, :id_number_hash, :id_last4, :id_country, 'active') "
                "RETURNING id, bidder_number, kind, full_name, email, mobile_e164, status, created_at"
            ),
            data,
        )
    ).mappings().one()
    return dict(row)


async def insert_company(handle: TxHandle, bidder_id: str, company_name: str, kra_pin: str, registration_no: str | None, authorised_person_role: str | None) -> None:
    await handle.conn.execute(
        text(
            "INSERT INTO lb.bidder_companies (bidder_id, company_name, kra_pin, registration_no, authorised_person_role) "
            "VALUES (:bidder_id, :company_name, :kra_pin, :registration_no, :authorised_person_role)"
        ),
        {
            "bidder_id": bidder_id,
            "company_name": company_name,
            "kra_pin": kra_pin,
            "registration_no": registration_no,
            "authorised_person_role": authorised_person_role,
        },
    )


async def find_bidder_by_mobile(handle: TxHandle, mobile: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {BIDDER_PUBLIC_COLUMNS} FROM lb.bidders b WHERE b.mobile_e164 = :mobile"),
            {"mobile": mobile},
        )
    ).mappings().first()
    return dict(row) if row else None


async def find_bidder_by_id(handle: TxHandle, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {BIDDER_PUBLIC_COLUMNS} FROM lb.bidders b WHERE b.id = :id"),
            {"id": bidder_id},
        )
    ).mappings().first()
    return dict(row) if row else None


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


async def issue_otp(handle: TxHandle, mobile: str, purpose: str, bidder_id: str, code: str) -> str:
    value = (
        await handle.conn.execute(
            text("SELECT lb.issue_otp(:mobile, :purpose, :bidder_id, :code)"),
            {"mobile": mobile, "purpose": purpose, "bidder_id": bidder_id, "code": code},
        )
    ).scalar()
    return str(value)


async def otp_context(handle: TxHandle, otp_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text("SELECT mobile_e164, bidder_id, purpose FROM lb.api_otp_context(:id)"),
            {"id": otp_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def verify_otp(handle: TxHandle, otp_id: str, code: str) -> str:
    return str(
        (
            await handle.conn.execute(
                text("SELECT lb.verify_otp(:id, :code)"),
                {"id": otp_id, "code": code},
            )
        ).scalar()
    )


async def touch_last_sign_in(handle: TxHandle, bidder_id: str) -> None:
    await handle.conn.execute(
        text("UPDATE lb.bidders SET last_sign_in_at = now() WHERE id = :id"),
        {"id": bidder_id},
    )


async def upsert_device(handle: TxHandle, bidder_id: str, device_hash: str, user_agent: str | None) -> str:
    existing = (
        await handle.conn.execute(
            text(
                "SELECT id, revoked_at FROM lb.bidder_devices WHERE bidder_id = :bidder_id AND device_hash = :device_hash "
                "ORDER BY revoked_at NULLS FIRST, first_seen_at DESC LIMIT 1"
            ),
            {"bidder_id": bidder_id, "device_hash": device_hash},
        )
    ).mappings().first()
    if existing and existing["revoked_at"] is None:
        await handle.conn.execute(
            text(
                "UPDATE lb.bidder_devices SET last_seen_at = now(), trusted_at = coalesce(trusted_at, now()), "
                "user_agent = coalesce(:user_agent, user_agent) WHERE id = :id"
            ),
            {"id": existing["id"], "user_agent": user_agent},
        )
        return str(existing["id"])
    new_id = str(
        (
            await handle.conn.execute(
                text(
                    "INSERT INTO lb.bidder_devices (bidder_id, device_hash, user_agent, first_seen_at, last_seen_at, trusted_at) "
                    "VALUES (:bidder_id, :device_hash, :user_agent, now(), now(), now()) RETURNING id"
                ),
                {"bidder_id": bidder_id, "device_hash": device_hash, "user_agent": user_agent},
            )
        ).scalar()
    )
    return new_id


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
