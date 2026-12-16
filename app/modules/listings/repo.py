from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

LISTING_COLS = (
    "l.id, l.vehicle_id, l.consignor_id, l.consignor_reference, l.yard_id, l.status, l.planned_auction_id, "
    "l.sale_reason, l.runs, l.keys_count, l.logbook_status, l.mileage_km, l.mileage_verified, l.notes_public, "
    "l.valuation_amount, l.reserve_amount, l.price_guide_min, l.price_guide_max, l.deposit_tier_id, "
    "l.open_for_viewings, l.import_row_id, l.submitted_at, l.submitted_by, l.reviewed_at, l.reviewed_by, "
    "l.review_outcome, l.review_note, l.missing_shots_approval_id, l.published_at, l.published_by, "
    "l.withdrawn_at, l.withdrawn_by, l.withdraw_reason, l.withdraw_note, l.withdraw_document_id, l.discarded_at, "
    "l.created_at, l.created_by, l.updated_at, l.updated_by, l.row_version, "
    "v.chassis_number, v.registration_number, v.make_id, mk.name AS make_name, v.model_id, md.name AS model_name, "
    "v.year_of_manufacture, v.colour, v.body_type, c.name AS consignor_name, y.name AS yard_name"
)
LISTING_FROM = (
    "FROM lb.listings l JOIN lb.vehicles v ON v.id = l.vehicle_id "
    "JOIN lb.makes mk ON mk.id = v.make_id JOIN lb.models md ON md.id = v.model_id "
    "JOIN lb.consignors c ON c.id = l.consignor_id JOIN lb.yards y ON y.id = l.yard_id "
)

EDITABLE = [
    "consignor_reference", "planned_auction_id", "sale_reason", "runs", "keys_count", "logbook_status",
    "mileage_km", "mileage_verified", "notes_public", "valuation_amount", "reserve_amount", "price_guide_min",
    "price_guide_max", "deposit_tier_id", "open_for_viewings", "yard_id",
]
UUID_FIELDS = {"planned_auction_id", "deposit_tier_id", "yard_id"}


async def insert_listing(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.listings (vehicle_id, consignor_id, consignor_reference, yard_id, status, planned_auction_id, "
            "sale_reason, runs, keys_count, logbook_status, mileage_km, mileage_verified, notes_public, valuation_amount, "
            "reserve_amount, price_guide_min, price_guide_max, deposit_tier_id, open_for_viewings, import_row_id) VALUES ("
            "CAST(:vehicle_id AS uuid), CAST(:consignor_id AS uuid), :consignor_reference, CAST(:yard_id AS uuid), 'draft', "
            "CAST(:planned_auction_id AS uuid), :sale_reason, :runs, :keys_count, :logbook_status, :mileage_km, "
            ":mileage_verified, :notes_public, :valuation_amount, :reserve_amount, :price_guide_min, :price_guide_max, "
            "CAST(:deposit_tier_id AS uuid), :open_for_viewings, CAST(:import_row_id AS uuid)) RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def lock_create_idempotency(handle: TxHandle, scope: str, key: str) -> None:
    await handle.conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:scope), hashtext(:key))"), {"scope": scope, "key": key})


async def get_create_idempotency(handle: TxHandle, scope: str, key: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT request_hash, listing_id FROM lb.listing_create_idempotency WHERE scope = :scope AND key = :key"),
        {"scope": scope, "key": key},
    )).mappings().first()
    return dict(row) if row else None


async def put_create_idempotency(handle: TxHandle, scope: str, key: str, request_hash: str, listing_id: str) -> None:
    await handle.conn.execute(
        text("INSERT INTO lb.listing_create_idempotency (scope, key, request_hash, listing_id) VALUES (:scope, :key, :request_hash, CAST(:listing_id AS uuid))"),
        {"scope": scope, "key": key, "request_hash": request_hash, "listing_id": listing_id},
    )


async def insert_status_event(handle: TxHandle, listing_id: str, from_status: str | None, to_status: str, actor_type: str, actor_id: str | None, reason: str | None) -> None:
    await handle.conn.execute(
        text(
            "INSERT INTO lb.listing_status_events (listing_id, from_status, to_status, actor_type, actor_id, reason, occurred_at) "
            "VALUES (:listing_id, :from_status, :to_status, :actor_type, :actor_id, :reason, now())"
        ),
        {"listing_id": listing_id, "from_status": from_status, "to_status": to_status, "actor_type": actor_type, "actor_id": actor_id, "reason": reason},
    )


async def get_listing(handle: TxHandle, listing_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {LISTING_COLS} {LISTING_FROM} WHERE l.id = :id"), {"id": listing_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_listings(handle: TxHandle, page: PageParams, status: str | None, q: str | None, consignor_id: str | None, yard_id: str | None, include_discarded: bool, allowed_yard_ids: list[str] | None = None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("l.status = :status")
        params["status"] = status
    else:
        where.append("l.status <> 'withdrawn'")
    if not include_discarded:
        where.append("l.discarded_at IS NULL")
    if consignor_id:
        where.append("l.consignor_id = :consignor_id")
        params["consignor_id"] = consignor_id
    if yard_id:
        where.append("l.yard_id = :yard_id")
        params["yard_id"] = yard_id
    if allowed_yard_ids is not None:
        where.append("l.yard_id = ANY(CAST(:allowed_yard_ids AS uuid[]))")
        params["allowed_yard_ids"] = allowed_yard_ids
    if q:
        where.append("(v.chassis_number ILIKE :q OR coalesce(v.registration_number, '') ILIKE :q OR mk.name ILIKE :q OR md.name ILIKE :q OR coalesce(l.consignor_reference, '') ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(f"SELECT {LISTING_COLS} {LISTING_FROM} WHERE " + " AND ".join(where) + " ORDER BY l.created_at DESC, l.id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_listing(handle: TxHandle, listing_id: str, data: dict) -> dict | None:
    sets = ", ".join(
        f"{c} = " + (f"coalesce(CAST(:{c} AS uuid), {c})" if c in UUID_FIELDS else f"coalesce(:{c}, {c})")
        for c in EDITABLE
    )
    params = {c: data.get(c) for c in EDITABLE}
    params.update({"id": listing_id, "v": data["row_version"]})
    row = (await handle.conn.execute(
        text(f"UPDATE lb.listings SET {sets} WHERE id = :id AND row_version = :v AND status = 'draft' AND discarded_at IS NULL RETURNING id"),
        params,
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def set_submitted(handle: TxHandle, listing_id: str, actor_id: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.listings SET status = 'in_review', submitted_at = now(), submitted_by = :actor, "
            "reviewed_at = NULL, reviewed_by = NULL, review_outcome = NULL, review_note = NULL "
            "WHERE id = :id AND status = 'draft' AND discarded_at IS NULL AND row_version = :v RETURNING id"
        ),
        {"id": listing_id, "actor": actor_id, "v": row_version},
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def set_review(handle: TxHandle, listing_id: str, outcome: str, note: str | None, actor_id: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.listings SET reviewed_at = now(), reviewed_by = :actor, review_outcome = :outcome, review_note = :note, "
            "status = CASE WHEN :outcome = 'sent_back' THEN 'draft' ELSE status END "
            "WHERE id = :id AND status = 'in_review' AND row_version = :v RETURNING id"
        ),
        {"id": listing_id, "outcome": outcome, "note": note, "actor": actor_id, "v": row_version},
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def missing_required_shots(handle: TxHandle, listing_id: str) -> list[str]:
    rows = (await handle.conn.execute(
        text(
            "SELECT st.code FROM lb.shot_types st JOIN lb.listings l ON l.id = :id JOIN lb.vehicles v ON v.id = l.vehicle_id "
            "WHERE st.required AND (st.body_types IS NULL OR v.body_type = ANY(st.body_types)) "
            "AND NOT EXISTS (SELECT 1 FROM lb.media m WHERE m.listing_id = l.id AND m.shot_type_code = st.code "
            "AND m.kind = 'photo' AND m.status IN ('uploaded', 'processed')) ORDER BY st.sort_order"
        ),
        {"id": listing_id},
    )).scalars().all()
    return list(rows)


async def consume_missing_shots(handle: TxHandle, approval_id: str, listing_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_consume_approval(CAST(:approval AS uuid), 'missing_shots', CAST(:listing AS uuid))"),
        {"approval": approval_id, "listing": listing_id},
    )


async def set_published(handle: TxHandle, listing_id: str, actor_id: str, missing_shots_approval_id: str | None, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.listings SET status = 'published', published_at = now(), published_by = :actor, "
            "missing_shots_approval_id = CAST(:approval AS uuid) "
            "WHERE id = :id AND status = 'in_review' AND review_outcome = 'approved' AND row_version = :v RETURNING id"
        ),
        {"id": listing_id, "actor": actor_id, "approval": missing_shots_approval_id, "v": row_version},
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def set_withdrawn(handle: TxHandle, listing_id: str, actor_id: str, reason: str, note: str | None, document_id: str | None, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.listings SET status = 'withdrawn', withdrawn_at = now(), withdrawn_by = :actor, withdraw_reason = :reason, "
            "withdraw_note = :note, withdraw_document_id = CAST(:doc AS uuid) "
            "WHERE id = :id AND status IN ('published', 're_auction') AND row_version = :v RETURNING id"
        ),
        {"id": listing_id, "actor": actor_id, "reason": reason, "note": note, "doc": document_id, "v": row_version},
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def set_discarded(handle: TxHandle, listing_id: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text("UPDATE lb.listings SET discarded_at = now() WHERE id = :id AND status = 'draft' AND discarded_at IS NULL AND row_version = :v RETURNING id"),
        {"id": listing_id, "v": row_version},
    )).mappings().first()
    return await get_listing(handle, listing_id) if row else None


async def list_events(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, listing_id, from_status, to_status, actor_type, actor_id, reason, occurred_at "
            "FROM lb.listing_status_events WHERE listing_id = :id ORDER BY occurred_at, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_media(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, listing_id, kind, shot_type_code, damage_point_id, storage_key, original_filename, mime_type, "
            "size_bytes, width, height, duration_s, exif_stripped, watermarked, sort_order, captured_by, captured_at, "
            "uploaded_at, status, rejected_reason, created_at, updated_at, row_version "
            "FROM lb.media WHERE listing_id = :id ORDER BY coalesce(sort_order, 32767), created_at, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_damage_points(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, listing_id, number, view, x_pct, y_pct, label, note, created_at, updated_at, row_version "
            "FROM lb.damage_points WHERE listing_id = :id ORDER BY number, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_condition_items(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, listing_id, kind, text, sort_order, created_at, updated_at, row_version "
            "FROM lb.condition_items WHERE listing_id = :id ORDER BY coalesce(sort_order, 32767), created_at, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def list_documents(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(
            "SELECT id, owner_type, owner_id, kind, visibility, storage_key, filename, mime_type, size_bytes, signed, "
            "signed_at, supersedes_id, created_at, updated_at, row_version "
            "FROM lb.documents WHERE owner_type = 'listing' AND owner_id = :id ORDER BY created_at DESC, id"
        ),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


RC_COLS = (
    "rc.id, rc.listing_id, rc.old_amount, rc.new_amount, rc.reason, rc.document_id, rc.approval_id, rc.status, "
    "rc.applied_at, rc.created_at, rc.updated_at, rc.row_version, ar.status AS approval_status "
)
RC_FROM = "FROM lb.reserve_changes rc LEFT JOIN lb.approval_requests ar ON ar.id = rc.approval_id "


async def list_reserve_changes(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {RC_COLS} {RC_FROM} WHERE rc.listing_id = :id ORDER BY rc.created_at DESC, rc.id"),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_reserve_change(handle: TxHandle, change_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {RC_COLS} {RC_FROM} WHERE rc.id = :id"), {"id": change_id}
    )).mappings().first()
    return dict(row) if row else None


async def insert_reserve_change(handle: TxHandle, listing_id: str, old_amount, new_amount, reason: str, document_id: str) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.reserve_changes (listing_id, old_amount, new_amount, reason, document_id, status) "
            "VALUES (:listing_id, :old_amount, :new_amount, :reason, CAST(:document_id AS uuid), 'pending') RETURNING id"
        ),
        {"listing_id": listing_id, "old_amount": old_amount, "new_amount": new_amount, "reason": reason, "document_id": document_id},
    )).mappings().one()
    return await get_reserve_change(handle, str(row["id"]))


async def apply_reserve_change(handle: TxHandle, change_id: str, approval_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.reserve_changes SET status = 'applied', approval_id = CAST(:approval AS uuid), applied_at = now() "
            "WHERE id = :id AND status = 'pending' RETURNING id, listing_id, new_amount"
        ),
        {"id": change_id, "approval": approval_id},
    )).mappings().first()
    if not row:
        return None
    await handle.conn.execute(
        text("UPDATE lb.listings SET reserve_amount = :amount WHERE id = :listing_id"),
        {"amount": row["new_amount"], "listing_id": row["listing_id"]},
    )
    return await get_reserve_change(handle, change_id)


async def reject_reserve_change(handle: TxHandle, change_id: str, reason: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.reserve_changes SET status = 'rejected', reason = reason || ' | rejected: ' || :reason "
            "WHERE id = :id AND status = 'pending' AND row_version = :v RETURNING id"
        ),
        {"id": change_id, "reason": reason, "v": row_version},
    )).mappings().first()
    return await get_reserve_change(handle, change_id) if row else None


async def document_exists(handle: TxHandle, document_id: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.documents WHERE id = :id"), {"id": document_id})).scalar())


async def yard_status(handle: TxHandle, yard_id: str) -> str | None:
    return (await handle.conn.execute(text("SELECT status FROM lb.yards WHERE id = :id"), {"id": yard_id})).scalar()


async def consignor_status(handle: TxHandle, consignor_id: str) -> str | None:
    return (await handle.conn.execute(text("SELECT status FROM lb.consignors WHERE id = :id"), {"id": consignor_id})).scalar()


async def vehicle_exists(handle: TxHandle, vehicle_id: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.vehicles WHERE id = :id"), {"id": vehicle_id})).scalar())
