from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

SAFE_BIDDER_COLS = (
    "id, bidder_number, kind, full_name, email, mobile_e164, mobile_verified_at, id_type, "
    "id_last4, id_country, status, suspended_at, suspended_by, suspension_reason, closed_at, "
    "close_reason, anonymised_at, last_sign_in_at, created_at, updated_at, row_version"
)
SAFE_BIDDER = ", ".join("b." + c.strip() for c in SAFE_BIDDER_COLS.split(","))

DATA_REQUEST_COLUMNS = (
    "id, bidder_id, type, received_at, channel, details, status, handled_by, completed_at, outcome_note, "
    "export_document_id, created_at, updated_at, row_version"
)


async def list_bidders(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if q:
        where.append(
            "(b.full_name ILIKE :q OR b.email::text ILIKE :q OR b.mobile_e164 ILIKE :q OR b.id_last4 = :exact "
            "OR b.bidder_number::text = :exact)"
        )
        params["q"] = f"%{q}%"
        params["exact"] = q.strip()
    if status:
        where.append("b.status = :status")
        params["status"] = status
    sql = (
        f"SELECT {SAFE_BIDDER}, c.company_name, c.kra_pin, c.registration_no "
        "FROM lb.bidders b LEFT JOIN lb.bidder_companies c ON c.bidder_id = b.id "
        "WHERE " + " AND ".join(where) + " ORDER BY b.created_at DESC, b.id LIMIT :limit OFFSET :offset"
    )
    rows = (await handle.conn.execute(text(sql), params)).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_bidder(handle: TxHandle, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"SELECT {SAFE_BIDDER}, c.company_name, c.kra_pin, c.registration_no, c.authorised_person_role, c.verified_at "
                "FROM lb.bidders b LEFT JOIN lb.bidder_companies c ON c.bidder_id = b.id WHERE b.id = :id"
            ),
            {"id": bidder_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def suspend(handle: TxHandle, bidder_id: str, reason: str, actor_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.bidders SET status = 'suspended', suspended_at = now(), suspended_by = :actor, "
                "suspension_reason = :reason WHERE id = :id AND status = 'active' "
                f"RETURNING {SAFE_BIDDER_COLS}"
            ),
            {"id": bidder_id, "reason": reason, "actor": actor_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def reinstate(handle: TxHandle, bidder_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.bidders SET status = 'active', suspended_at = NULL, suspended_by = NULL, suspension_reason = NULL "
                "WHERE id = :id AND status = 'suspended' "
                f"RETURNING {SAFE_BIDDER_COLS}"
            ),
            {"id": bidder_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def has_balance(handle: TxHandle, bidder_id: str) -> bool:
    value = (
        await handle.conn.execute(
            text(
                "SELECT EXISTS(SELECT 1 FROM lb.deposits d WHERE d.bidder_id = :id AND lb.deposit_available(d.id) > 0) "
                "OR EXISTS(SELECT 1 FROM lb.sales s WHERE s.bidder_id = :id AND lb.sale_outstanding(s.id) > 0)"
            ),
            {"id": bidder_id},
        )
    ).scalar()
    return bool(value)


async def set_closed(handle: TxHandle, bidder_id: str, reason: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.bidders SET status = 'closed', closed_at = now(), close_reason = :reason "
                "WHERE id = :id AND status <> 'closed' "
                f"RETURNING {SAFE_BIDDER_COLS}"
            ),
            {"id": bidder_id, "reason": reason},
        )
    ).mappings().first()
    return dict(row) if row else None


async def correct_bidder(handle: TxHandle, params: dict) -> None:
    await handle.conn.execute(
        text(
            "SELECT lb.api_correct_bidder(:p_bidder, :p_full_name, CAST(:p_email AS citext), :p_mobile, :p_id_type, "
            ":p_id_number_enc, :p_id_number_hash, :p_id_last4, :p_id_country, :p_company_name, :p_kra_pin, :p_registration_no)"
        ),
        params,
    )


async def anonymise(handle: TxHandle, bidder_id: str) -> None:
    await handle.conn.execute(text("SELECT lb.api_anonymise_bidder(:id)"), {"id": bidder_id})


async def create_data_request(handle: TxHandle, bidder_id: str, req_type: str, details: str | None) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.data_requests (bidder_id, type, received_at, channel, details, status) "
                "VALUES (:bidder_id, :type, now(), 'web', :details, 'open') "
                f"RETURNING {DATA_REQUEST_COLUMNS}"
            ),
            {"bidder_id": bidder_id, "type": req_type, "details": details},
        )
    ).mappings().one()
    return dict(row)


async def list_my_data_requests(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(f"SELECT {DATA_REQUEST_COLUMNS} FROM lb.data_requests WHERE bidder_id = :bid ORDER BY received_at DESC"),
            {"bid": bidder_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def list_data_requests(handle: TxHandle, page: PageParams, status: str | None, req_type: str | None, bidder_id: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("r.status = :status")
        params["status"] = status
    if req_type:
        where.append("r.type = :type")
        params["type"] = req_type
    if bidder_id:
        where.append("r.bidder_id = :bidder_id")
        params["bidder_id"] = bidder_id
    sql = (
        "SELECT r.id, r.bidder_id, r.type, r.received_at, r.channel, r.details, r.status, r.handled_by, "
        "r.completed_at, r.outcome_note, r.export_document_id, r.created_at, r.updated_at, r.row_version, "
        "b.bidder_number, b.full_name AS bidder_name "
        "FROM lb.data_requests r JOIN lb.bidders b ON b.id = r.bidder_id "
        "WHERE " + " AND ".join(where) + " ORDER BY r.received_at DESC, r.id LIMIT :limit OFFSET :offset"
    )
    rows = (await handle.conn.execute(text(sql), params)).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def resolve_data_request(handle: TxHandle, request_id: str, status: str, note: str, export_document_id: str | None, actor_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.data_requests SET status = :status, handled_by = :actor, completed_at = now(), "
                "outcome_note = :note, export_document_id = coalesce(CAST(:export AS uuid), export_document_id) "
                "WHERE id = :id AND status = 'open' "
                f"RETURNING {DATA_REQUEST_COLUMNS}"
            ),
            {"id": request_id, "status": status, "note": note, "export": export_document_id, "actor": actor_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_data_request(handle: TxHandle, request_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {DATA_REQUEST_COLUMNS} FROM lb.data_requests WHERE id = :id"),
            {"id": request_id},
        )
    ).mappings().first()
    return dict(row) if row else None
