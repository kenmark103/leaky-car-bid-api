from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

AUCTION_COLS = (
    "a.id, a.name, a.mode, a.status, a.bidding_opens_at, a.first_lot_closes_at, a.lot_gap_seconds, "
    "a.anti_snipe_window_s, a.anti_snipe_extension_s, a.viewing_from, a.viewing_to, a.bank_deposit_deadline, "
    "a.mpesa_deposit_deadline, a.lots_per_deposit, a.settings_version_id, a.description_public, a.published_at, "
    "a.published_by, a.cancelled_at, a.cancelled_by, a.cancel_reason, a.created_at, a.created_by, a.updated_at, "
    "a.updated_by, a.row_version, sv.version_no AS settings_version_no"
)
AUCTION_FROM = "FROM lb.auctions a LEFT JOIN lb.settings_versions sv ON sv.id = a.settings_version_id "

CHANGE_COLS = (
    "c.id, c.auction_id, c.kind, c.old_auction_date, c.new_auction_date, c.new_bidding_opens_at, c.new_viewing_from, "
    "c.new_viewing_to, c.reason, c.sms_text, c.approval_id, c.status, c.applied_at, c.created_at, c.created_by, "
    "c.updated_at, c.updated_by, c.row_version, ar.status AS approval_status"
)
CHANGE_FROM = "FROM lb.auction_changes c LEFT JOIN lb.approval_requests ar ON ar.id = c.approval_id "

EDITABLE = [
    "name", "auction_date", "bidding_opens_at", "first_lot_closes_at", "lot_gap_seconds", "viewing_from",
    "viewing_to", "bank_deposit_deadline", "mpesa_deposit_deadline", "lots_per_deposit", "description_public",
]


async def get_in_force_settings_id(handle: TxHandle) -> str | None:
    value = (await handle.conn.execute(
        text("SELECT id FROM lb.settings_versions WHERE status = 'in_force' ORDER BY effective_from DESC NULLS LAST, version_no DESC LIMIT 1")
    )).scalar()
    return str(value) if value else None


async def insert_auction(handle: TxHandle, data: dict) -> str:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.auctions (name, mode, auction_date, status, bidding_opens_at, first_lot_closes_at, lot_gap_seconds, "
            "anti_snipe_window_s, anti_snipe_extension_s, viewing_from, viewing_to, bank_deposit_deadline, "
            "mpesa_deposit_deadline, lots_per_deposit, settings_version_id, description_public) VALUES ("
            ":name, :mode, :auction_date, 'draft', :bidding_opens_at, :first_lot_closes_at, :lot_gap_seconds, "
            ":anti_snipe_window_s, :anti_snipe_extension_s, :viewing_from, :viewing_to, :bank_deposit_deadline, "
            ":mpesa_deposit_deadline, :lots_per_deposit, CAST(:settings_version_id AS uuid), :description_public) RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def get_auction(handle: TxHandle, auction_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {AUCTION_COLS} {AUCTION_FROM} WHERE a.id = :id"), {"id": auction_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_auctions(handle: TxHandle, page: PageParams, status: str | None, q: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("a.status = :status")
        params["status"] = status
    if q:
        where.append("(a.name ILIKE :q OR coalesce(a.description_public, '') ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(
            f"SELECT {AUCTION_COLS}, (SELECT count(*) FROM lb.lots l WHERE l.auction_id = a.id AND l.status <> 'cancelled') AS lot_count "
            f"{AUCTION_FROM} WHERE " + " AND ".join(where) + " ORDER BY a.auction_date DESC, a.created_at DESC, a.id LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_auction_draft(handle: TxHandle, auction_id: str, data: dict, row_version: int) -> bool:
    fields = [f for f in EDITABLE if f in data]
    if not fields:
        row = (await handle.conn.execute(
            text("SELECT id FROM lb.auctions WHERE id = :id AND status = 'draft' AND row_version = :v"),
            {"id": auction_id, "v": row_version},
        )).first()
        return row is not None
    sets = ", ".join(f"{c} = :{c}" for c in fields)
    params = {c: data[c] for c in fields}
    params.update({"id": auction_id, "v": row_version})
    row = (await handle.conn.execute(
        text(f"UPDATE lb.auctions SET {sets} WHERE id = :id AND status = 'draft' AND row_version = :v RETURNING id"),
        params,
    )).mappings().first()
    return row is not None


async def update_auction_dates(handle: TxHandle, auction_id: str, data: dict) -> bool:
    fields = [f for f in ("auction_date", "bidding_opens_at", "viewing_from", "viewing_to", "first_lot_closes_at") if f in data]
    if not fields:
        return True
    sets = ", ".join(f"{c} = :{c}" for c in fields)
    params = {c: data[c] for c in fields}
    params["id"] = auction_id
    row = (await handle.conn.execute(
        text(f"UPDATE lb.auctions SET {sets} WHERE id = :id AND status NOT IN ('closed', 'cancelled') RETURNING id"),
        params,
    )).mappings().first()
    return row is not None


async def publish_auction(handle: TxHandle, auction_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_publish_auction(CAST(:id AS uuid))"), {"id": auction_id}
    )


async def reschedule_lots(handle: TxHandle, auction_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_reschedule_lots(CAST(:id AS uuid))"), {"id": auction_id}
    )


async def cancel_auction(handle: TxHandle, auction_id: str, reason: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_cancel_auction(CAST(:id AS uuid), :reason)"),
        {"id": auction_id, "reason": reason},
    )


async def yard_exists(handle: TxHandle, yard_id: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.yards WHERE id = :id"), {"id": yard_id})).scalar())


async def list_yards(handle: TxHandle, auction_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT y.id, y.code, y.name, y.status FROM lb.auction_yards ay JOIN lb.yards y ON y.id = ay.yard_id "
            "WHERE ay.auction_id = :id ORDER BY y.name, y.id"
        ),
        {"id": auction_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def replace_yards(handle: TxHandle, auction_id: str, yard_ids: list[str]) -> None:
    await handle.conn.execute(text("DELETE FROM lb.auction_yards WHERE auction_id = :id"), {"id": auction_id})
    for yard_id in yard_ids:
        await handle.conn.execute(
            text("INSERT INTO lb.auction_yards (auction_id, yard_id) VALUES (CAST(:auction_id AS uuid), CAST(:yard_id AS uuid))"),
            {"auction_id": auction_id, "yard_id": yard_id},
        )


async def list_changes(handle: TxHandle, auction_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {CHANGE_COLS} {CHANGE_FROM} WHERE c.auction_id = :id ORDER BY c.created_at DESC, c.id"),
        {"id": auction_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_change(handle: TxHandle, change_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {CHANGE_COLS} {CHANGE_FROM} WHERE c.id = :id"), {"id": change_id}
    )).mappings().first()
    return dict(row) if row else None


async def insert_change(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.auction_changes (auction_id, kind, old_auction_date, new_auction_date, new_bidding_opens_at, "
            "new_viewing_from, new_viewing_to, reason, sms_text, status) VALUES (CAST(:auction_id AS uuid), :kind, "
            ":old_auction_date, :new_auction_date, :new_bidding_opens_at, :new_viewing_from, :new_viewing_to, :reason, "
            ":sms_text, 'pending') RETURNING id"
        ),
        data,
    )).mappings().one()
    return await get_change(handle, str(row["id"]))


async def apply_change(handle: TxHandle, change_id: str, approval_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.auction_changes SET status = 'applied', approval_id = CAST(:approval AS uuid), applied_at = now() "
            "WHERE id = :id AND status = 'pending' RETURNING id"
        ),
        {"id": change_id, "approval": approval_id},
    )).mappings().first()
    return await get_change(handle, change_id) if row else None


async def reject_change(handle: TxHandle, change_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.auction_changes SET status = 'rejected' "
            "WHERE id = :id AND status = 'pending' RETURNING id"
        ),
        {"id": change_id},
    )).mappings().first()
    return await get_change(handle, change_id) if row else None


PUBLIC_AUCTION_COLS = (
    "a.id, a.name, a.mode, a.auction_date, a.status, a.bidding_opens_at, a.first_lot_closes_at, a.lot_gap_seconds, "
    "a.anti_snipe_window_s, a.anti_snipe_extension_s, a.viewing_from, a.viewing_to, a.lots_per_deposit, "
    "a.description_public, a.published_at, "
    "(SELECT count(*) FROM lb.lots l WHERE l.auction_id = a.id AND l.status NOT IN ('withdrawn', 'cancelled')) AS lot_count, "
    "coalesce((SELECT jsonb_agg(jsonb_build_object('id', y.id, 'code', y.code, 'name', y.name) ORDER BY y.name, y.id) "
    "FROM lb.auction_yards ay JOIN lb.yards y ON y.id = ay.yard_id WHERE ay.auction_id = a.id), '[]'::jsonb) AS yards"
)


async def public_list_auctions(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    where = ["a.status IN ('published', 'live', 'paused')"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if q:
        where.append("(a.name ILIKE :q OR coalesce(a.description_public, '') ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(
            f"SELECT {PUBLIC_AUCTION_COLS} FROM lb.auctions a WHERE " + " AND ".join(where) +
            " ORDER BY a.auction_date ASC, a.bidding_opens_at ASC, a.id LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def public_get_auction(handle: TxHandle, auction_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"SELECT {PUBLIC_AUCTION_COLS} FROM lb.auctions a WHERE a.id = :id "
            "AND a.status IN ('published', 'live', 'paused', 'closed')"
        ),
        {"id": auction_id},
    )).mappings().first()
    return dict(row) if row else None
