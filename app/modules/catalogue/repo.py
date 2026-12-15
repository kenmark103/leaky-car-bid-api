from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate


async def list_makes(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    where = "TRUE"
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if q:
        where = "name ILIKE :q"
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(f"SELECT id, name, created_at, updated_at, row_version FROM lb.makes WHERE {where} ORDER BY name, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_make(handle: TxHandle, make_id: int) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, name, created_at, updated_at, row_version FROM lb.makes WHERE id = :id"), {"id": make_id}
    )).mappings().first()
    return dict(row) if row else None


async def next_make_id(handle: TxHandle) -> int:
    return int((await handle.conn.execute(text("SELECT coalesce(max(id), 0) + 1 FROM lb.makes"))).scalar())


async def insert_make(handle: TxHandle, make_id: int, name: str) -> dict:
    row = (await handle.conn.execute(
        text("INSERT INTO lb.makes (id, name) VALUES (:id, :name) RETURNING id, name, created_at, updated_at, row_version"),
        {"id": make_id, "name": name.strip()},
    )).mappings().one()
    return dict(row)


async def update_make(handle: TxHandle, make_id: int, name: str, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text("UPDATE lb.makes SET name = :name WHERE id = :id AND row_version = :v RETURNING id, name, created_at, updated_at, row_version"),
        {"id": make_id, "name": name.strip(), "v": row_version},
    )).mappings().first()
    return dict(row) if row else None


async def list_models(handle: TxHandle, page: PageParams, make_id: int | None, q: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if make_id is not None:
        where.append("m.make_id = :make_id")
        params["make_id"] = make_id
    if q:
        where.append("m.name ILIKE :q")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(
            "SELECT m.id, m.make_id, mk.name AS make_name, m.name, m.body_type, m.created_at, m.updated_at, m.row_version "
            "FROM lb.models m JOIN lb.makes mk ON mk.id = m.make_id WHERE " + " AND ".join(where) +
            " ORDER BY mk.name, m.name, m.id LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_model(handle: TxHandle, model_id: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "SELECT m.id, m.make_id, mk.name AS make_name, m.name, m.body_type, m.created_at, m.updated_at, m.row_version "
            "FROM lb.models m JOIN lb.makes mk ON mk.id = m.make_id WHERE m.id = :id"
        ),
        {"id": model_id},
    )).mappings().first()
    return dict(row) if row else None


async def next_model_id(handle: TxHandle) -> int:
    return int((await handle.conn.execute(text("SELECT coalesce(max(id), 0) + 1 FROM lb.models"))).scalar())


async def insert_model(handle: TxHandle, model_id: int, make_id: int, name: str, body_type: str | None) -> dict:
    await handle.conn.execute(
        text("INSERT INTO lb.models (id, make_id, name, body_type) VALUES (:id, :make_id, :name, :body_type)"),
        {"id": model_id, "make_id": make_id, "name": name.strip(), "body_type": body_type},
    )
    return await get_model(handle, model_id)


async def update_model(handle: TxHandle, model_id: int, name: str | None, body_type: str | None, row_version: int) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.models SET name = coalesce(:name, name), body_type = coalesce(:body_type, body_type) "
            "WHERE id = :id AND row_version = :v RETURNING id"
        ),
        {"id": model_id, "name": name.strip() if name is not None else None, "body_type": body_type, "v": row_version},
    )).mappings().first()
    return await get_model(handle, model_id) if row else None


VEHICLE_SELECT = (
    "SELECT v.id, v.chassis_number, v.registration_number, v.make_id, mk.name AS make_name, v.model_id, "
    "md.name AS model_name, v.year_of_manufacture, v.first_registration_year, v.body_type, v.doors, v.seats, "
    "v.engine_cc, v.fuel, v.transmission, v.drive, v.steering, v.colour, v.created_at, v.updated_at, v.row_version "
    "FROM lb.vehicles v JOIN lb.makes mk ON mk.id = v.make_id JOIN lb.models md ON md.id = v.model_id "
)


async def list_vehicles(handle: TxHandle, page: PageParams, make_id: int | None, model_id: int | None, q: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if make_id is not None:
        where.append("v.make_id = :make_id")
        params["make_id"] = make_id
    if model_id is not None:
        where.append("v.model_id = :model_id")
        params["model_id"] = model_id
    if q:
        where.append("(v.chassis_number ILIKE :q OR v.registration_number ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(VEHICLE_SELECT + "WHERE " + " AND ".join(where) + " ORDER BY v.created_at DESC, v.id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_vehicle(handle: TxHandle, vehicle_id: str) -> dict | None:
    row = (await handle.conn.execute(text(VEHICLE_SELECT + "WHERE v.id = :id"), {"id": vehicle_id})).mappings().first()
    return dict(row) if row else None


async def insert_vehicle(handle: TxHandle, data: dict) -> dict:
    vehicle_id = (await handle.conn.execute(
        text(
            "INSERT INTO lb.vehicles (chassis_number, registration_number, make_id, model_id, year_of_manufacture, "
            "first_registration_year, body_type, doors, seats, engine_cc, fuel, transmission, drive, steering, colour) "
            "VALUES (:chassis_number, :registration_number, :make_id, :model_id, :year_of_manufacture, "
            ":first_registration_year, :body_type, :doors, :seats, :engine_cc, :fuel, :transmission, :drive, :steering, :colour) RETURNING id"
        ),
        data,
    )).scalar()
    return await get_vehicle(handle, str(vehicle_id))


async def update_vehicle(handle: TxHandle, vehicle_id: str, data: dict) -> dict | None:
    cols = [
        "chassis_number", "registration_number", "make_id", "model_id", "year_of_manufacture",
        "first_registration_year", "body_type", "doors", "seats", "engine_cc", "fuel", "transmission",
        "drive", "steering", "colour",
    ]
    sets = ", ".join(f"{c} = coalesce(:{c}, {c})" for c in cols)
    params = {c: data.get(c) for c in cols}
    params.update({"id": vehicle_id, "v": data["row_version"]})
    row = (await handle.conn.execute(
        text(f"UPDATE lb.vehicles SET {sets} WHERE id = :id AND row_version = :v RETURNING id"), params
    )).mappings().first()
    return await get_vehicle(handle, vehicle_id) if row else None
