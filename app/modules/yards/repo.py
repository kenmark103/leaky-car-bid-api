from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

YARD_COLS = (
    "id, code, name, address, gate_pass_address, latitude, longitude, phone, status, "
    "created_at, updated_at, row_version"
)
HOURS_COLS = "yard_id, weekday, open, opens_at, closes_at, created_at, updated_at, row_version"
RULES_COLS = (
    "yard_id, visit_minutes, people_per_visit, video_minutes, video_clerks, cutoff_hours, no_show_limit, "
    "created_at, updated_at, row_version"
)
CLOSURE_COLS = "id, yard_id, date, reason, bookings_moved, created_at, updated_at, row_version"
BOOKING_COLS = "b.id, b.bidder_id, b.yard_id, b.kind, b.starts_at, b.ends_at, b.status, b.channel, b.booked_by_staff_id, b.created_at"


async def list_yards(handle: TxHandle, page: PageParams, active_only: bool, q: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if active_only:
        where.append("status = 'active'")
    if q:
        where.append("(name ILIKE :q OR code ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(f"SELECT {YARD_COLS} FROM lb.yards WHERE " + " AND ".join(where) + " ORDER BY name, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_yard(handle: TxHandle, yard_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {YARD_COLS} FROM lb.yards WHERE id = :id"), {"id": yard_id}
    )).mappings().first()
    return dict(row) if row else None


async def insert_yard(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.yards (code, name, address, gate_pass_address, latitude, longitude, phone, status) "
            "VALUES (:code, :name, :address, :gate_pass_address, :latitude, :longitude, :phone, :status) "
            f"RETURNING {YARD_COLS}"
        ),
        data,
    )).mappings().one()
    return dict(row)


async def update_yard(handle: TxHandle, yard_id: str, data: dict) -> dict | None:
    cols = ["code", "name", "address", "gate_pass_address", "latitude", "longitude", "phone", "status"]
    sets = ", ".join(f"{c} = coalesce(:{c}, {c})" for c in cols)
    params = {c: data.get(c) for c in cols}
    params.update({"id": yard_id, "v": data["row_version"]})
    row = (await handle.conn.execute(
        text(f"UPDATE lb.yards SET {sets} WHERE id = :id AND row_version = :v RETURNING {YARD_COLS}"), params
    )).mappings().first()
    return dict(row) if row else None


async def list_hours(handle: TxHandle, yard_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {HOURS_COLS} FROM lb.yard_hours WHERE yard_id = :yard_id ORDER BY weekday"),
        {"yard_id": yard_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_hours_day(handle: TxHandle, yard_id: str, weekday: int) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {HOURS_COLS} FROM lb.yard_hours WHERE yard_id = :yard_id AND weekday = :weekday"),
        {"yard_id": yard_id, "weekday": weekday},
    )).mappings().first()
    return dict(row) if row else None


async def insert_hours(handle: TxHandle, yard_id: str, day: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.yard_hours (yard_id, weekday, open, opens_at, closes_at) "
            "VALUES (:yard_id, :weekday, :open, :opens_at, :closes_at) RETURNING " + HOURS_COLS
        ),
        {"yard_id": yard_id, **day},
    )).mappings().one()
    return dict(row)


async def update_hours(handle: TxHandle, yard_id: str, day: dict, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.yard_hours SET open = :open, opens_at = :opens_at, closes_at = :closes_at "
            "WHERE yard_id = :yard_id AND weekday = :weekday AND row_version = :v RETURNING " + HOURS_COLS
        ),
        {"yard_id": yard_id, "weekday": day["weekday"], "open": day["open"], "opens_at": day["opens_at"],
         "closes_at": day["closes_at"], "v": row_version},
    )).mappings().first()
    return dict(row) if row else None


async def get_rules(handle: TxHandle, yard_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {RULES_COLS} FROM lb.yard_booking_rules WHERE yard_id = :yard_id"), {"yard_id": yard_id}
    )).mappings().first()
    return dict(row) if row else None


async def insert_rules(handle: TxHandle, yard_id: str, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.yard_booking_rules (yard_id, visit_minutes, people_per_visit, video_minutes, video_clerks, "
            "cutoff_hours, no_show_limit) VALUES (:yard_id, :visit_minutes, :people_per_visit, :video_minutes, "
            ":video_clerks, :cutoff_hours, :no_show_limit) RETURNING " + RULES_COLS
        ),
        {"yard_id": yard_id, **data},
    )).mappings().one()
    return dict(row)


async def update_rules(handle: TxHandle, yard_id: str, data: dict, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.yard_booking_rules SET visit_minutes = :visit_minutes, people_per_visit = :people_per_visit, "
            "video_minutes = :video_minutes, video_clerks = :video_clerks, cutoff_hours = :cutoff_hours, "
            "no_show_limit = :no_show_limit WHERE yard_id = :yard_id AND row_version = :v RETURNING " + RULES_COLS
        ),
        {"yard_id": yard_id, **data, "v": row_version},
    )).mappings().first()
    return dict(row) if row else None


async def list_closures(handle: TxHandle, page: PageParams, yard_id: str | None, date_from, date_to, include_all_yards: bool = True) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if yard_id:
        if include_all_yards:
            where.append("(yard_id = :yard_id OR yard_id IS NULL)")
        else:
            where.append("yard_id = :yard_id")
        params["yard_id"] = yard_id
    if date_from:
        where.append("date >= :date_from")
        params["date_from"] = date_from
    if date_to:
        where.append("date <= :date_to")
        params["date_to"] = date_to
    rows = (await handle.conn.execute(
        text(f"SELECT {CLOSURE_COLS} FROM lb.yard_closures WHERE " + " AND ".join(where) + " ORDER BY date, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_closure(handle: TxHandle, closure_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {CLOSURE_COLS} FROM lb.yard_closures WHERE id = :id"), {"id": closure_id}
    )).mappings().first()
    return dict(row) if row else None

async def todays_bookings(handle: TxHandle, yard_id: str) -> list[dict]:
    rows = (await handle.conn.execute(text(f"SELECT {BOOKING_COLS}, u.full_name AS bidder_name FROM lb.viewing_bookings b LEFT JOIN lb.bidders u ON u.id = b.bidder_id WHERE b.yard_id = CAST(:yard AS uuid) AND b.starts_at::date = current_date AND b.status IN ('booked','checked_in') ORDER BY b.starts_at, b.id"), {"yard": yard_id})).mappings().all()
    return [dict(r) for r in rows]


async def insert_closure(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.yard_closures (yard_id, date, reason) VALUES (CAST(:yard_id AS uuid), :date, :reason) "
            "RETURNING " + CLOSURE_COLS
        ),
        data,
    )).mappings().one()
    return dict(row)


async def update_closure(handle: TxHandle, closure_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.yard_closures SET date = coalesce(:date, date), reason = coalesce(:reason, reason), "
            "bookings_moved = coalesce(:bookings_moved, bookings_moved) WHERE id = :id AND row_version = :v "
            "RETURNING " + CLOSURE_COLS
        ),
        {"id": closure_id, "date": data.get("date"), "reason": data.get("reason"),
         "bookings_moved": data.get("bookings_moved"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None
