from sqlalchemy import text

from app.core.deps import TxHandle

MEDIA_COLS = (
    "id, listing_id, capture_id, capture_revision, kind, shot_type_code, damage_point_id, storage_key, original_filename, mime_type, size_bytes, "
    "width, height, duration_s, exif_stripped, watermarked, sort_order, captured_by, captured_at, uploaded_at, "
    "status, rejected_reason, created_at, updated_at, row_version"
)
DAMAGE_COLS = "id, listing_id, number, view, x_pct, y_pct, label, note, created_at, updated_at, row_version"
CONDITION_COLS = "id, listing_id, kind, text, sort_order, created_at, updated_at, row_version"


async def listing_info(handle: TxHandle, listing_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, yard_id, status, discarded_at FROM lb.listings WHERE id = :id"), {"id": listing_id}
    )).mappings().first()
    return dict(row) if row else None


async def shot_type_exists(handle: TxHandle, code: str) -> bool:
    return bool((await handle.conn.execute(text("SELECT 1 FROM lb.shot_types WHERE code = :code"), {"code": code})).scalar())


async def insert_media(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.media (listing_id, capture_id, capture_revision, kind, shot_type_code, storage_key, original_filename, mime_type, size_bytes, "
            "sha256, exif_stripped, sort_order, captured_at, uploaded_at, status) VALUES (CAST(:listing_id AS uuid), CAST(:capture_id AS uuid), :capture_revision, :kind, :shot_type_code, "
            ":storage_key, :original_filename, :mime_type, :size_bytes, :sha256, :exif_stripped, :sort_order, coalesce(:captured_at, now()), now(), 'uploaded') "
            f"RETURNING {MEDIA_COLS}"
        ),
        data,
    )).mappings().one()
    return dict(row)


async def get_capture(handle: TxHandle, listing_id: str, capture_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, listing_id, capture_id, capture_revision, kind, shot_type_code, storage_key, original_filename, mime_type, size_bytes, sha256, exif_stripped, sort_order, captured_at, uploaded_at, status, row_version FROM lb.media WHERE listing_id = :listing_id AND capture_id = CAST(:capture_id AS uuid)"),
        {"listing_id": listing_id, "capture_id": capture_id},
    )).mappings().first()
    return dict(row) if row else None


async def latest_capture_revision(handle: TxHandle, listing_id: str, shot_type_code: str) -> int | None:
    return (await handle.conn.execute(
        text("SELECT max(capture_revision) FROM lb.media WHERE listing_id = :listing_id AND shot_type_code = :shot_type_code AND status <> 'rejected'"),
        {"listing_id": listing_id, "shot_type_code": shot_type_code},
    )).scalar()


async def get_media(handle: TxHandle, media_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {MEDIA_COLS} FROM lb.media WHERE id = :id"), {"id": media_id})).mappings().first()
    return dict(row) if row else None


async def update_media(handle: TxHandle, media_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.media SET shot_type_code = coalesce(:shot_type_code, shot_type_code), "
            "sort_order = coalesce(:sort_order, sort_order), status = coalesce(:status, status), "
            "rejected_reason = coalesce(:rejected_reason, rejected_reason) "
            f"WHERE id = :id AND row_version = :v AND kind IS NOT NULL RETURNING {MEDIA_COLS}"
        ),
        {"id": media_id, "shot_type_code": data.get("shot_type_code"), "sort_order": data.get("sort_order"),
         "status": data.get("status"), "rejected_reason": data.get("rejected_reason"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None


async def list_media(handle: TxHandle, listing_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {MEDIA_COLS} FROM lb.media WHERE listing_id = :id ORDER BY coalesce(sort_order, 32767), created_at, id"),
        {"id": listing_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def insert_damage(handle: TxHandle, listing_id: str, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.damage_points (listing_id, number, view, x_pct, y_pct, label, note) "
            "VALUES (CAST(:listing_id AS uuid), :number, :view, :x_pct, :y_pct, :label, :note) "
            f"RETURNING {DAMAGE_COLS}"
        ),
        {"listing_id": listing_id, **data},
    )).mappings().one()
    return dict(row)


async def get_damage(handle: TxHandle, damage_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {DAMAGE_COLS} FROM lb.damage_points WHERE id = :id"), {"id": damage_id})).mappings().first()
    return dict(row) if row else None


async def update_damage(handle: TxHandle, damage_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.damage_points SET number = coalesce(:number, number), view = coalesce(:view, view), "
            "x_pct = coalesce(:x_pct, x_pct), y_pct = coalesce(:y_pct, y_pct), label = coalesce(:label, label), "
            "note = coalesce(:note, note) "
            f"WHERE id = :id AND row_version = :v RETURNING {DAMAGE_COLS}"
        ),
        {"id": damage_id, "number": data.get("number"), "view": data.get("view"), "x_pct": data.get("x_pct"),
         "y_pct": data.get("y_pct"), "label": data.get("label"), "note": data.get("note"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None


async def insert_condition(handle: TxHandle, listing_id: str, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.condition_items (listing_id, kind, text, sort_order) "
            "VALUES (CAST(:listing_id AS uuid), :kind, :text, :sort_order) "
            f"RETURNING {CONDITION_COLS}"
        ),
        {"listing_id": listing_id, **data},
    )).mappings().one()
    return dict(row)


async def get_condition(handle: TxHandle, item_id: str) -> dict | None:
    row = (await handle.conn.execute(text(f"SELECT {CONDITION_COLS} FROM lb.condition_items WHERE id = :id"), {"id": item_id})).mappings().first()
    return dict(row) if row else None


async def update_condition(handle: TxHandle, item_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.condition_items SET kind = coalesce(:kind, kind), text = coalesce(:text, text), "
            "sort_order = coalesce(:sort_order, sort_order) "
            f"WHERE id = :id AND row_version = :v RETURNING {CONDITION_COLS}"
        ),
        {"id": item_id, "kind": data.get("kind"), "text": data.get("text"), "sort_order": data.get("sort_order"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None
