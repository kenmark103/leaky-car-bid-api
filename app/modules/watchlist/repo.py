from sqlalchemy import text

from app.core.deps import TxHandle

ITEM_COLS = (
    "w.listing_id, w.watched_at, w.source, li.status AS listing_status, li.yard_id, y.name AS yard_name, "
    "v.id AS vehicle_id, v.make_id, mk.name AS make_name, v.model_id, md.name AS model_name, "
    "v.year_of_manufacture, v.colour, li.runs, li.sale_reason, li.price_guide_min, li.price_guide_max, "
    "(SELECT count(*) FROM lb.watchlist_items w2 WHERE w2.listing_id = w.listing_id) AS watcher_count, "
    "lot.id AS lot_id, lot.auction_id, lot.lot_number, lot.status AS lot_status, lot.opening_bid, "
    "lot.current_close_at, lot.high_bid_id, hb.amount AS high_amount, a.name AS auction_name, a.status AS auction_status"
)
ITEM_FROM = (
    "FROM lb.watchlist_items w JOIN lb.listings li ON li.id = w.listing_id "
    "JOIN lb.vehicles v ON v.id = li.vehicle_id JOIN lb.makes mk ON mk.id = v.make_id "
    "JOIN lb.models md ON md.id = v.model_id JOIN lb.yards y ON y.id = li.yard_id "
    "LEFT JOIN LATERAL (SELECT l.* FROM lb.lots l WHERE l.listing_id = w.listing_id "
    "AND l.status IN ('scheduled', 'open', 'paused', 'closed') ORDER BY l.created_at DESC LIMIT 1) lot ON TRUE "
    "LEFT JOIN lb.auctions a ON a.id = lot.auction_id LEFT JOIN lb.bids hb ON hb.id = lot.high_bid_id "
)


async def list_watchlist(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {ITEM_COLS} {ITEM_FROM} WHERE w.bidder_id = :bidder ORDER BY w.watched_at DESC, w.listing_id"),
        {"bidder": bidder_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_item(handle: TxHandle, bidder_id: str, listing_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {ITEM_COLS} {ITEM_FROM} WHERE w.bidder_id = :bidder AND w.listing_id = :listing"),
        {"bidder": bidder_id, "listing": listing_id},
    )).mappings().first()
    return dict(row) if row else None


async def insert_item(handle: TxHandle, bidder_id: str, listing_id: str, source: str) -> bool:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.watchlist_items (bidder_id, listing_id, watched_at, source, created_by) "
            "VALUES (CAST(:bidder AS uuid), CAST(:listing AS uuid), now(), :source, CAST(:bidder AS uuid)) "
            "ON CONFLICT (bidder_id, listing_id) DO NOTHING RETURNING listing_id"
        ),
        {"bidder": bidder_id, "listing": listing_id, "source": source},
    )).mappings().first()
    return row is not None


async def delete_item(handle: TxHandle, bidder_id: str, listing_id: str) -> bool:
    row = (await handle.conn.execute(
        text(
            "DELETE FROM lb.watchlist_items WHERE bidder_id = :bidder AND listing_id = :listing RETURNING listing_id"
        ),
        {"bidder": bidder_id, "listing": listing_id},
    )).mappings().first()
    return row is not None


async def listing_for_watch(handle: TxHandle, listing_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, status, discarded_at FROM lb.listings WHERE id = :id"), {"id": listing_id}
    )).mappings().first()
    return dict(row) if row else None


async def lot_listing(handle: TxHandle, lot_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, listing_id, status FROM lb.lots WHERE id = :id"), {"id": lot_id}
    )).mappings().first()
    return dict(row) if row else None
