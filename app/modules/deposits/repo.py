from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate
from app.modules.payments.repo import INTENT_COLS, PAYMENT_COLS

LOT_CONTEXT_SQL = (
    "SELECT lot.id AS lot_id, lot.lot_number, lot.status AS lot_status, lot.auction_id, "
    "li.id AS listing_id, li.status AS listing_status, li.discarded_at AS listing_discarded_at, "
    "li.deposit_tier_id, li.valuation_amount, "
    "a.name AS auction_name, a.mode AS auction_mode, a.auction_date, a.status AS auction_status, "
    "a.mpesa_deposit_deadline, a.bank_deposit_deadline, a.lots_per_deposit, a.settings_version_id, "
    "v.id AS vehicle_id, mk.name AS make_name, md.name AS model_name, v.year_of_manufacture, v.colour "
    "FROM lb.lots lot JOIN lb.auctions a ON a.id = lot.auction_id "
    "JOIN lb.listings li ON li.id = lot.listing_id "
    "JOIN lb.vehicles v ON v.id = li.vehicle_id "
    "JOIN lb.makes mk ON mk.id = v.make_id "
    "JOIN lb.models md ON md.id = v.model_id "
    "WHERE lot.id = CAST(:id AS uuid)"
)

TIER_COLS = "id, settings_version_id, tier_no, valuation_max, deposit_amount, methods"

DEPOSIT_SUMMARY_COLS = (
    "d.id, d.bidder_id, b.bidder_number, b.full_name AS bidder_name, "
    "d.auction_id, a.name AS auction_name, a.auction_date, a.status AS auction_status, "
    "d.tier_id, d.amount, d.lots_covered, d.method, d.payment_intent_id, d.status, d.cleared_at, "
    "d.carried_to_auction_id, d.created_at, d.created_by, d.updated_at, d.updated_by, d.row_version, "
    "t.tier_no, t.valuation_max, t.deposit_amount AS tier_deposit_amount, "
    "coalesce(db.funded, 0) AS funded, coalesce(db.available, 0) AS available, "
    "coalesce(db.lots_held, 0) AS lots_held"
)
DEPOSIT_SUMMARY_FROM = (
    "FROM lb.deposits d JOIN lb.bidders b ON b.id = d.bidder_id "
    "JOIN lb.auctions a ON a.id = d.auction_id "
    "LEFT JOIN lb.deposit_tiers t ON t.id = d.tier_id "
    "LEFT JOIN lb.deposit_balances db ON db.deposit_id = d.id "
)


async def get_lot_context(handle: TxHandle, lot_id: str) -> dict | None:
    row = (await handle.conn.execute(text(LOT_CONTEXT_SQL), {"id": lot_id})).mappings().first()
    return dict(row) if row else None


async def get_tier_for_version(handle: TxHandle, tier_id: str, settings_version_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"SELECT {TIER_COLS} FROM lb.deposit_tiers "
                "WHERE id = CAST(:id AS uuid) AND settings_version_id = CAST(:v AS uuid)"
            ),
            {"id": tier_id, "v": settings_version_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_valuation_tier(handle: TxHandle, settings_version_id: str, valuation) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"SELECT {TIER_COLS} FROM lb.deposit_tiers "
                "WHERE settings_version_id = CAST(:v AS uuid) "
                "AND (valuation_max IS NULL OR coalesce(CAST(:valuation AS numeric), 0) <= valuation_max) "
                "ORDER BY tier_no LIMIT 1"
            ),
            {"v": settings_version_id, "valuation": valuation},
        )
    ).mappings().first()
    return dict(row) if row else None


async def db_now(handle: TxHandle):
    return (await handle.conn.execute(text("SELECT now()"))).scalar()


async def get_deposit(handle: TxHandle, deposit_id: str, bidder_id: str | None = None) -> dict | None:
    sql = f"SELECT {DEPOSIT_SUMMARY_COLS} {DEPOSIT_SUMMARY_FROM} WHERE d.id = CAST(:id AS uuid)"
    params: dict = {"id": deposit_id}
    if bidder_id is not None:
        sql += " AND d.bidder_id = CAST(:bidder_id AS uuid)"
        params["bidder_id"] = bidder_id
    row = (await handle.conn.execute(text(sql), params)).mappings().first()
    return dict(row) if row else None


async def list_deposits(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    status: str | None = None,
    auction_id: str | None = None,
    bidder_number: int | None = None,
    q: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if bidder_id:
        where.append("d.bidder_id = CAST(:bidder_id AS uuid)")
        params["bidder_id"] = bidder_id
    if status:
        where.append("d.status = :status")
        params["status"] = status
    if auction_id:
        where.append("d.auction_id = CAST(:auction_id AS uuid)")
        params["auction_id"] = auction_id
    if bidder_number is not None:
        where.append("b.bidder_number = :bidder_number")
        params["bidder_number"] = bidder_number
    if q:
        where.append("(b.full_name ILIKE :q OR b.bidder_number::text = :q_exact)")
        params["q"] = f"%{q}%"
        params["q_exact"] = q
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {DEPOSIT_SUMMARY_COLS} {DEPOSIT_SUMMARY_FROM} WHERE "
                + " AND ".join(where)
                + " ORDER BY d.created_at DESC, d.id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def holds_for_deposit(handle: TxHandle, deposit_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                "SELECT h.id, h.deposit_id, h.lot_id, h.state, h.held_at, h.released_at, h.release_reason, "
                "h.created_at, h.created_by, h.updated_at, h.updated_by, h.row_version, "
                "l.lot_number, l.status AS lot_status "
                "FROM lb.deposit_lot_holds h JOIN lb.lots l ON l.id = h.lot_id "
                "WHERE h.deposit_id = CAST(:id AS uuid) ORDER BY h.held_at DESC, h.id"
            ),
            {"id": deposit_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def intents_for_deposit(handle: TxHandle, deposit_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {INTENT_COLS} FROM lb.payment_intents WHERE deposit_id = CAST(:id AS uuid) "
                "ORDER BY created_at DESC, id"
            ),
            {"id": deposit_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def payments_for_deposit(handle: TxHandle, deposit_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {', '.join('p.' + c.strip() for c in PAYMENT_COLS.split(','))} "
                "FROM lb.payments p JOIN lb.payment_intents i ON i.id = p.payment_intent_id "
                "WHERE i.deposit_id = CAST(:id AS uuid) ORDER BY p.confirmed_at DESC, p.id"
            ),
            {"id": deposit_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def create_deposit(
    handle: TxHandle,
    bidder_id: str,
    auction_id: str,
    tier_id: str,
    method: str,
    key: str,
    msisdn: str | None,
) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "SELECT deposit_id, payment_intent_id, reference, replayed FROM lb.api_create_deposit("
                "CAST(:bidder AS uuid), CAST(:auction AS uuid), CAST(:tier AS uuid), CAST(:method AS text), "
                "CAST(:key AS text), CAST(:msisdn AS text))"
            ),
            {
                "bidder": bidder_id,
                "auction": auction_id,
                "tier": tier_id,
                "method": method,
                "key": key,
                "msisdn": msisdn,
            },
        )
    ).mappings().one()
    return {
        "deposit_id": str(row["deposit_id"]),
        "payment_intent_id": str(row["payment_intent_id"]),
        "reference": row["reference"],
        "replayed": bool(row["replayed"]),
    }


async def create_mpesa_intent(handle: TxHandle, bidder_id: str, deposit_id: str, key: str, msisdn: str | None) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "SELECT payment_intent_id, reference, replayed FROM lb.api_create_deposit_mpesa_intent("
                "CAST(:bidder AS uuid), CAST(:deposit AS uuid), CAST(:key AS text), CAST(:msisdn AS text))"
            ),
            {"bidder": bidder_id, "deposit": deposit_id, "key": key, "msisdn": msisdn},
        )
    ).mappings().one()
    return {
        "payment_intent_id": str(row["payment_intent_id"]),
        "reference": row["reference"],
        "replayed": bool(row["replayed"]),
    }
