from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

ADMIN_LOT_COLS = (
    "lot.id, lot.auction_id, a.name AS auction_name, a.status AS auction_status, lot.listing_id, lot.lot_number, "
    "lot.sequence, lot.opening_bid, lot.scheduled_close_at, lot.current_close_at, lot.extensions_count, lot.status, "
    "lot.paused_remaining_ms, lot.reserve_snapshot, lot.high_bid_id, lot.high_bidder_id, lot.bid_count, lot.result, "
    "lot.closed_at, lot.withdrawn_at, lot.withdrawn_by, lot.withdraw_reason, lot.created_at, lot.created_by, "
    "lot.updated_at, lot.updated_by, lot.row_version, hb.amount AS high_amount, li.status AS listing_status, "
    "li.yard_id, y.name AS yard_name, mk.name AS make_name, md.name AS model_name, v.year_of_manufacture, v.colour, "
    "v.chassis_number, li.sale_reason, li.runs, "
    "(SELECT count(*) FROM lb.watchlist_items w WHERE w.listing_id = lot.listing_id) AS watcher_count"
)
ADMIN_LOT_FROM = (
    "FROM lb.lots lot JOIN lb.auctions a ON a.id = lot.auction_id JOIN lb.listings li ON li.id = lot.listing_id "
    "JOIN lb.vehicles v ON v.id = li.vehicle_id JOIN lb.makes mk ON mk.id = v.make_id JOIN lb.models md ON md.id = v.model_id "
    "JOIN lb.yards y ON y.id = li.yard_id LEFT JOIN lb.bids hb ON hb.id = lot.high_bid_id "
)

PUBLIC_LOT_COLS = (
    "lot.id, lot.auction_id, lot.lot_number, lot.sequence, lot.opening_bid, lot.scheduled_close_at, lot.current_close_at, "
    "lot.extensions_count, lot.status, lot.bid_count, lot.result, lot.closed_at, hb.amount AS high_amount, "
    "a.name AS auction_name, a.auction_date, a.status AS auction_status, a.bidding_opens_at, a.first_lot_closes_at, "
    "li.id AS listing_id, li.yard_id, y.name AS yard_name, y.code AS yard_code, v.id AS vehicle_id, v.make_id, "
    "mk.name AS make_name, v.model_id, md.name AS model_name, v.year_of_manufacture, v.colour, "
    "coalesce(v.body_type, md.body_type) AS body_type, v.fuel, v.transmission, v.drive, li.mileage_km, li.runs, "
    "li.sale_reason, li.notes_public, li.price_guide_min, li.price_guide_max, li.open_for_viewings, "
    "(SELECT count(*) FROM lb.watchlist_items w WHERE w.listing_id = li.id) AS watcher_count"
)
PUBLIC_LOT_FROM = (
    "FROM lb.lots lot JOIN lb.auctions a ON a.id = lot.auction_id JOIN lb.listings li ON li.id = lot.listing_id "
    "JOIN lb.vehicles v ON v.id = li.vehicle_id JOIN lb.makes mk ON mk.id = v.make_id JOIN lb.models md ON md.id = v.model_id "
    "JOIN lb.yards y ON y.id = li.yard_id LEFT JOIN lb.bids hb ON hb.id = lot.high_bid_id "
)


async def get_lot(handle: TxHandle, lot_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {ADMIN_LOT_COLS} {ADMIN_LOT_FROM} WHERE lot.id = :id"), {"id": lot_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_admin_lots(handle: TxHandle, auction_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {ADMIN_LOT_COLS} {ADMIN_LOT_FROM} WHERE lot.auction_id = :id ORDER BY lot.sequence, lot.lot_number, lot.id"),
        {"id": auction_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_listing_brief(handle: TxHandle, listing_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "SELECT id, status, discarded_at, planned_auction_id, vehicle_id, consignor_id, yard_id, reserve_amount, "
            "valuation_amount, published_at FROM lb.listings WHERE id = :id"
        ),
        {"id": listing_id},
    )).mappings().first()
    return dict(row) if row else None


async def active_lot_for_listing(handle: TxHandle, listing_id: str) -> str | None:
    value = (await handle.conn.execute(
        text("SELECT id FROM lb.lots WHERE listing_id = :id AND status IN ('scheduled', 'open', 'paused') LIMIT 1"),
        {"id": listing_id},
    )).scalar()
    return str(value) if value else None


async def lot_number_exists(handle: TxHandle, auction_id: str, lot_number: str, exclude_id: str | None = None) -> bool:
    row = (await handle.conn.execute(
        text(
            "SELECT 1 FROM lb.lots WHERE auction_id = :auction_id AND lower(lot_number) = lower(:lot_number) "
            "AND status NOT IN ('withdrawn', 'cancelled') AND (CAST(:exclude AS uuid) IS NULL OR id <> CAST(:exclude AS uuid)) LIMIT 1"
        ),
        {"auction_id": auction_id, "lot_number": lot_number, "exclude": exclude_id},
    )).scalar()
    return bool(row)


async def sequence_exists(handle: TxHandle, auction_id: str, sequence: int, exclude_id: str | None = None) -> bool:
    row = (await handle.conn.execute(
        text(
            "SELECT 1 FROM lb.lots WHERE auction_id = :auction_id AND sequence = :sequence "
            "AND status NOT IN ('withdrawn', 'cancelled') AND (CAST(:exclude AS uuid) IS NULL OR id <> CAST(:exclude AS uuid)) LIMIT 1"
        ),
        {"auction_id": auction_id, "sequence": sequence, "exclude": exclude_id},
    )).scalar()
    return bool(row)


async def max_sequence(handle: TxHandle, auction_id: str) -> int:
    value = (await handle.conn.execute(
        text("SELECT coalesce(max(sequence), 0) FROM lb.lots WHERE auction_id = :id"),
        {"id": auction_id},
    )).scalar()
    return int(value or 0)


async def insert_lot(handle: TxHandle, data: dict) -> str:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.lots (auction_id, listing_id, lot_number, sequence, opening_bid, scheduled_close_at, "
            "current_close_at, status) VALUES (CAST(:auction_id AS uuid), CAST(:listing_id AS uuid), :lot_number, "
            ":sequence, :opening_bid, :scheduled_close_at, :scheduled_close_at, 'scheduled') RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def update_lot(handle: TxHandle, lot_id: str, data: dict) -> None:
    await handle.conn.execute(
        text(
            "SELECT lb.api_update_lot(CAST(:id AS uuid), :lot_number, :sequence, :opening_bid, :scheduled_close_at, :row_version)"
        ),
        {"id": lot_id, **data},
    )


async def reorder_lots(handle: TxHandle, auction_id: str, lot_ids: list[str]) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_reorder_lots(CAST(:auction AS uuid), :ids)"),
        {"auction": auction_id, "ids": ",".join(lot_ids)},
    )


async def withdraw_lot(handle: TxHandle, lot_id: str, reason: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_withdraw_lot(CAST(:id AS uuid), :reason)"),
        {"id": lot_id, "reason": reason},
    )


async def set_listing_in_auction(handle: TxHandle, listing_id: str) -> bool:
    row = (await handle.conn.execute(
        text("UPDATE lb.listings SET status = 'in_auction' WHERE id = :id AND status = 'published' RETURNING id"),
        {"id": listing_id},
    )).mappings().first()
    return row is not None


async def get_listing_status(handle: TxHandle, listing_id: str) -> str | None:
    return (await handle.conn.execute(
        text("SELECT status FROM lb.listings WHERE id = :id"), {"id": listing_id}
    )).scalar()


async def insert_listing_event(handle: TxHandle, listing_id: str, from_status: str | None, to_status: str, actor_type: str, actor_id: str | None, reason: str) -> None:
    await handle.conn.execute(
        text(
            "INSERT INTO lb.listing_status_events (listing_id, from_status, to_status, actor_type, actor_id, reason, occurred_at) "
            "VALUES (CAST(:listing_id AS uuid), :from_status, :to_status, :actor_type, CAST(:actor_id AS uuid), :reason, now())"
        ),
        {"listing_id": listing_id, "from_status": from_status, "to_status": to_status, "actor_type": actor_type, "actor_id": actor_id, "reason": reason},
    )


async def public_get_lot(handle: TxHandle, lot_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"SELECT {PUBLIC_LOT_COLS} {PUBLIC_LOT_FROM} WHERE lot.id = :id "
            "AND a.status IN ('published', 'live', 'paused', 'closed') AND lot.status NOT IN ('withdrawn', 'cancelled') "
            "AND li.discarded_at IS NULL AND li.status <> 'withdrawn'"
        ),
        {"id": lot_id},
    )).mappings().first()
    return dict(row) if row else None


async def list_public_lots_for_auction(handle: TxHandle, auction_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            f"SELECT {PUBLIC_LOT_COLS} {PUBLIC_LOT_FROM} WHERE lot.auction_id = :id "
            "AND lot.status NOT IN ('withdrawn', 'cancelled') AND li.discarded_at IS NULL "
            "ORDER BY lot.sequence, lot.lot_number, lot.id"
        ),
        {"id": auction_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def public_search(
    handle: TxHandle,
    page: PageParams,
    *,
    q: str | None,
    make_id: int | None,
    model_id: int | None,
    year_from: int | None,
    year_to: int | None,
    condition: str | None,
    category: str | None,
    price_min,
    price_max,
    yard_id: str | None,
    auction_id: str | None,
    auction_date_from,
    auction_date_to,
    sort: str,
) -> dict:
    where = [
        "a.status IN ('published', 'live', 'paused')",
        "lot.status NOT IN ('withdrawn', 'cancelled')",
        "li.discarded_at IS NULL",
        "li.status <> 'withdrawn'",
    ]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if q:
        where.append(
            "(mk.name ILIKE :q OR md.name ILIKE :q OR a.name ILIKE :q OR lot.lot_number ILIKE :q "
            "OR coalesce(li.notes_public, '') ILIKE :q)"
        )
        params["q"] = f"%{q}%"
    if make_id is not None:
        where.append("v.make_id = :make_id")
        params["make_id"] = make_id
    if model_id is not None:
        where.append("v.model_id = :model_id")
        params["model_id"] = model_id
    if year_from is not None:
        where.append("v.year_of_manufacture >= :year_from")
        params["year_from"] = year_from
    if year_to is not None:
        where.append("v.year_of_manufacture <= :year_to")
        params["year_to"] = year_to
    if condition:
        where.append("li.runs = :condition")
        params["condition"] = condition
    if category:
        where.append("lower(coalesce(v.body_type, md.body_type)) = lower(:category)")
        params["category"] = category
    if price_min is not None:
        where.append("coalesce(li.price_guide_max, li.price_guide_min) >= :price_min")
        params["price_min"] = price_min
    if price_max is not None:
        where.append("coalesce(li.price_guide_min, li.price_guide_max) <= :price_max")
        params["price_max"] = price_max
    if yard_id:
        where.append("li.yard_id = :yard_id")
        params["yard_id"] = yard_id
    if auction_id:
        where.append("lot.auction_id = :auction_id")
        params["auction_id"] = auction_id
    if auction_date_from is not None:
        where.append("a.auction_date >= :auction_date_from")
        params["auction_date_from"] = auction_date_from
    if auction_date_to is not None:
        where.append("a.auction_date <= :auction_date_to")
        params["auction_date_to"] = auction_date_to
    order = {
        "closing_soon": "lot.current_close_at ASC, lot.id",
        "newest": "li.published_at DESC NULLS LAST, lot.id",
        "price_asc": "lot.opening_bid ASC, lot.id",
        "price_desc": "lot.opening_bid DESC, lot.id",
    }.get(sort, "lot.current_close_at ASC, lot.id")
    filtered = " AND ".join(where)
    rows = (await handle.conn.execute(
        text(
            f"SELECT {PUBLIC_LOT_COLS} {PUBLIC_LOT_FROM} WHERE " + filtered +
            f" ORDER BY {order} LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()
    result = paginate([dict(r) for r in rows], page)
    facet_rows = (await handle.conn.execute(
        text(
            "SELECT v.make_id, mk.name AS make_name, v.model_id, md.name AS model_name, "
            "li.yard_id, y.name AS yard_name, li.runs AS condition, "
            "coalesce(v.body_type, md.body_type) AS category, a.auction_date, count(*) AS count "
            f"{PUBLIC_LOT_FROM} WHERE {filtered} "
            "GROUP BY v.make_id, mk.name, v.model_id, md.name, li.yard_id, y.name, li.runs, "
            "coalesce(v.body_type, md.body_type), a.auction_date"
        ),
        params,
    )).mappings().all()
    def aggregate(value_key: str, name_key: str | None = None) -> list[dict]:
        buckets: dict[tuple, dict] = {}
        for row in facet_rows:
            value = row[value_key]
            if value is None:
                continue
            key = (value, row[name_key] if name_key else None)
            bucket = buckets.setdefault(key, {"count": 0})
            if name_key:
                bucket.update({"id": value, "name": row[name_key]})
            else:
                bucket["value"] = value
            bucket["count"] += int(row["count"])
        return sorted(buckets.values(), key=lambda item: (str(item.get("name") or item.get("value") or item.get("id"))))

    result["facets"] = {
        "makes": aggregate("make_id", "make_name"),
        "models": aggregate("model_id", "model_name"),
        "yards": aggregate("yard_id", "yard_name"),
        "conditions": aggregate("condition"),
        "categories": aggregate("category"),
        "auction_dates": aggregate("auction_date"),
    }
    return result


async def public_lot_media(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, kind, shot_type_code, damage_point_id, mime_type, size_bytes, width, height, duration_s, "
            "sort_order, storage_key FROM lb.media WHERE listing_id = :id "
            "AND status = 'processed' AND watermarked = true ORDER BY coalesce(sort_order, 32767), created_at, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def public_lot_documents(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT d.id, d.kind, d.filename, d.mime_type, d.storage_key "
            "FROM lb.documents d WHERE d.owner_type = 'listing' AND d.owner_id = :id "
            "AND d.visibility = 'public' AND d.signed = true AND d.mime_type = 'application/pdf' "
            "AND NOT EXISTS (SELECT 1 FROM lb.documents newer WHERE newer.supersedes_id = d.id "
            "AND newer.visibility = 'public') ORDER BY d.created_at DESC, d.id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def public_lot_conditions(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, kind, text, sort_order FROM lb.condition_items WHERE listing_id = :id "
            "ORDER BY coalesce(sort_order, 32767), created_at, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def public_lot_damage(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, number, view, x_pct, y_pct, label, note FROM lb.damage_points WHERE listing_id = :id "
            "ORDER BY number, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]
