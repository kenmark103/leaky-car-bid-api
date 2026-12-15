import json

from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

BATCH_COLS = (
    "id, consignor_id, file_document_id, planned_auction_id, column_mapping, defaults, rows_total, rows_ready, "
    "rows_error, rows_duplicate, status, imported_at, imported_by, created_at, updated_at, row_version"
)
ROW_COLS = (
    "id, batch_id, row_number, raw, status, errors, duplicate_of_listing_id, listing_id, created_at, updated_at, row_version"
)


async def insert_batch(handle: TxHandle, data: dict) -> dict:
    params = dict(data)
    params["column_mapping"] = json.dumps(data.get("column_mapping") or {})
    params["defaults"] = json.dumps(data.get("defaults") or {})
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.import_batches (id, consignor_id, file_document_id, planned_auction_id, column_mapping, defaults, "
            "rows_total, status) VALUES (CAST(:id AS uuid), CAST(:consignor_id AS uuid), CAST(:file_document_id AS uuid), "
            "CAST(:planned_auction_id AS uuid), CAST(:column_mapping AS jsonb), CAST(:defaults AS jsonb), :rows_total, 'mapping') "
            f"RETURNING {BATCH_COLS}"
        ),
        params,
    )).mappings().one()
    return _decode_batch(dict(row))


def _decode_batch(row: dict) -> dict:
    return row


async def get_batch(handle: TxHandle, batch_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {BATCH_COLS} FROM lb.import_batches WHERE id = :id"), {"id": batch_id})).mappings().first()
    return _decode_batch(dict(row)) if row else None


async def get_batch_for_update(handle: TxHandle, batch_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {BATCH_COLS} FROM lb.import_batches WHERE id = :id FOR UPDATE"), {"id": batch_id})).mappings().first()
    return _decode_batch(dict(row)) if row else None


async def list_batches(handle: TxHandle, page: PageParams, status: str | None, consignor_id: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("status = :status")
        params["status"] = status
    if consignor_id:
        where.append("consignor_id = :consignor_id")
        params["consignor_id"] = consignor_id
    rows = (await handle.conn.execute(
        text(f"SELECT {BATCH_COLS} FROM lb.import_batches WHERE " + " AND ".join(where) + " ORDER BY created_at DESC, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_batch_counts(handle: TxHandle, batch_id: str, counts: dict, status: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"UPDATE lb.import_batches SET rows_total = :rows_total, rows_ready = :rows_ready, rows_error = :rows_error, "
            f"rows_duplicate = :rows_duplicate, status = :status WHERE id = :id RETURNING {BATCH_COLS}"
        ),
        {"id": batch_id, **counts, "status": status},
    )).mappings().first()
    return dict(row) if row else None


async def get_batch_rows(handle: TxHandle, batch_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {ROW_COLS} FROM lb.import_rows WHERE batch_id = :id ORDER BY row_number, id"),
        {"id": batch_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def update_batch_mapping(handle: TxHandle, batch_id: str, column_mapping: dict, defaults: dict | None) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"UPDATE lb.import_batches SET column_mapping = CAST(:mapping AS jsonb), defaults = coalesce(CAST(:defaults AS jsonb), defaults), "
            f"status = 'mapping', rows_ready = 0, rows_error = 0, rows_duplicate = 0 WHERE id = :id AND status IN ('mapping', 'checked') "
            f"RETURNING {BATCH_COLS}"
        ),
        {"id": batch_id, "mapping": json.dumps(column_mapping), "defaults": json.dumps(defaults) if defaults is not None else None},
    )).mappings().first()
    return dict(row) if row else None


async def set_batch_imported(handle: TxHandle, batch_id: str, actor_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            f"UPDATE lb.import_batches SET status = 'imported', imported_at = now(), imported_by = :actor "
            f"WHERE id = :id AND status = 'checked' RETURNING {BATCH_COLS}"
        ),
        {"id": batch_id, "actor": actor_id},
    )).mappings().first()
    return dict(row) if row else None


async def set_batch_abandoned(handle: TxHandle, batch_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"UPDATE lb.import_batches SET status = 'abandoned' WHERE id = :id AND status IN ('mapping', 'checked') RETURNING {BATCH_COLS}"),
        {"id": batch_id},
    )).mappings().first()
    return dict(row) if row else None


async def insert_rows(handle: TxHandle, batch_id: str, rows: list[dict]) -> None:
    for row in rows:
        await handle.conn.execute(
            text(
                "INSERT INTO lb.import_rows (batch_id, row_number, raw, status) VALUES (CAST(:batch_id AS uuid), :row_number, CAST(:raw AS jsonb), :status)"
            ),
            {"batch_id": batch_id, "row_number": row["row_number"], "raw": json.dumps(row["raw"]), "status": row.get("status", "ready")},
        )


async def list_rows(handle: TxHandle, batch_id: str, page: PageParams | None = None, status: str | None = None) -> dict:
    where = ["batch_id = :batch_id"]
    params: dict = {"batch_id": batch_id}
    if status:
        where.append("status = :status")
        params["status"] = status
    if page is None:
        rows = (await handle.conn.execute(
            text(f"SELECT {ROW_COLS} FROM lb.import_rows WHERE " + " AND ".join(where) + " ORDER BY row_number"),
            params,
        )).mappings().all()
        return {"items": [dict(r) for r in rows], "next_cursor": None}
    params.update({"limit": page.limit + 1, "offset": page.offset})
    rows = (await handle.conn.execute(
        text(f"SELECT {ROW_COLS} FROM lb.import_rows WHERE " + " AND ".join(where) + " ORDER BY row_number LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_row(handle: TxHandle, row_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {ROW_COLS} FROM lb.import_rows WHERE id = :id"), {"id": row_id})).mappings().first()
    return dict(row) if row else None


async def update_row_check(handle: TxHandle, row_id: str, status: str, errors: list | None, duplicate_of_listing_id: str | None) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.import_rows SET status = :status, errors = CAST(:errors AS jsonb), "
            "duplicate_of_listing_id = CAST(:dup AS uuid) WHERE id = :id"
        ),
        {"id": row_id, "status": status, "errors": json.dumps(errors) if errors else None, "dup": duplicate_of_listing_id},
    )


async def update_row_imported(handle: TxHandle, row_id: str, listing_id: str) -> None:
    await handle.conn.execute(
        text("UPDATE lb.import_rows SET status = 'imported', listing_id = CAST(:listing AS uuid) WHERE id = :id"),
        {"id": row_id, "listing": listing_id},
    )


async def reset_rows(handle: TxHandle, batch_id: str) -> None:
    await handle.conn.execute(
        text("UPDATE lb.import_rows SET status = 'ready', errors = NULL, duplicate_of_listing_id = NULL WHERE batch_id = :id AND status IN ('ready', 'error', 'duplicate', 'skipped')"),
        {"id": batch_id},
    )


async def all_makes(handle: TxHandle) -> dict[str, int]:
    rows = (await handle.conn.execute(text("SELECT id, name FROM lb.makes"))).mappings().all()
    return {r["name"].lower(): r["id"] for r in rows}


async def all_models(handle: TxHandle) -> dict[tuple[int, str], int]:
    rows = (await handle.conn.execute(text("SELECT id, make_id, name FROM lb.models"))).mappings().all()
    return {(r["make_id"], r["name"].lower()): r["id"] for r in rows}


async def find_vehicle_by_chassis(handle: TxHandle, chassis: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "SELECT v.id, (SELECT l.id FROM lb.listings l WHERE l.vehicle_id = v.id ORDER BY l.created_at DESC LIMIT 1) AS listing_id "
            "FROM lb.vehicles v WHERE upper(v.chassis_number) = upper(:chassis)"
        ),
        {"chassis": chassis},
    )).mappings().first()
    return dict(row) if row else None


async def insert_vehicle_for_import(handle: TxHandle, data: dict) -> str:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.vehicles (chassis_number, registration_number, make_id, model_id, year_of_manufacture, body_type, colour) "
            "VALUES (:chassis_number, :registration_number, :make_id, :model_id, :year_of_manufacture, :body_type, :colour) RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def insert_import_listing(handle: TxHandle, data: dict) -> str:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.listings (vehicle_id, consignor_id, consignor_reference, yard_id, status, planned_auction_id, "
            "sale_reason, runs, mileage_km, valuation_amount, reserve_amount, import_row_id) VALUES ("
            "CAST(:vehicle_id AS uuid), CAST(:consignor_id AS uuid), :consignor_reference, CAST(:yard_id AS uuid), 'draft', "
            "CAST(:planned_auction_id AS uuid), :sale_reason, :runs, :mileage_km, :valuation_amount, :reserve_amount, "
            "CAST(:import_row_id AS uuid)) RETURNING id"
        ),
        data,
    )).mappings().one()
    return str(row["id"])


async def consignor_status(handle: TxHandle, consignor_id: str) -> str | None:
    return (await handle.conn.execute(text("SELECT status FROM lb.consignors WHERE id = :id"), {"id": consignor_id})).scalar()


async def yard_active(handle: TxHandle, yard_id: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.yards WHERE id = :id AND status = 'active'"), {"id": yard_id})).scalar())


async def auction_exists(handle: TxHandle, auction_id: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.auctions WHERE id = :id"), {"id": auction_id})).scalar())


async def insert_status_event(handle: TxHandle, listing_id: str, actor_id: str | None, reason: str) -> None:
    await handle.conn.execute(
        text(
            "INSERT INTO lb.listing_status_events (listing_id, from_status, to_status, actor_type, actor_id, reason, occurred_at) "
            "VALUES (:listing_id, NULL, 'draft', 'staff', :actor_id, :reason, now())"
        ),
        {"listing_id": listing_id, "actor_id": actor_id, "reason": reason},
    )
