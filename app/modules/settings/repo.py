from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

VERSION_COLS = (
    "id, version_no, status, effective_from, lots_per_deposit, mpesa_limit, premium_rate, vat_rate, "
    "first_payment_pct, first_payment_hours, balance_days, reminder_offsets_h, bank_deposit_lead_days, "
    "bidder_retention_years, approval_id, created_at, updated_at, row_version"
)
TIER_COLS = "id, settings_version_id, tier_no, valuation_max, deposit_amount, methods, created_at, updated_at, row_version"
BAND_COLS = "id, settings_version_id, from_amount, to_amount, increment, created_at, updated_at, row_version"


async def current_settings(handle: TxHandle) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {VERSION_COLS} FROM lb.settings_versions WHERE status = 'in_force' ORDER BY version_no DESC LIMIT 1")
    )).mappings().first()
    if not row:
        return None
    version = dict(row)
    version["deposit_tiers"] = [dict(r) for r in (await handle.conn.execute(
        text(f"SELECT {TIER_COLS} FROM lb.deposit_tiers WHERE settings_version_id = :id ORDER BY tier_no"),
        {"id": version["id"]},
    )).mappings().all()]
    version["increment_bands"] = [dict(r) for r in (await handle.conn.execute(
        text(f"SELECT {BAND_COLS} FROM lb.increment_bands WHERE settings_version_id = :id ORDER BY from_amount"),
        {"id": version["id"]},
    )).mappings().all()]
    return version


async def list_versions(handle: TxHandle, page: PageParams, status: str | None) -> dict:
    where = "TRUE"
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where = "status = :status"
        params["status"] = status
    rows = (await handle.conn.execute(
        text(f"SELECT {VERSION_COLS} FROM lb.settings_versions WHERE {where} ORDER BY version_no DESC LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_version(handle: TxHandle, version_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {VERSION_COLS} FROM lb.settings_versions WHERE id = :id"), {"id": version_id}
    )).mappings().first()
    if not row:
        return None
    version = dict(row)
    version["deposit_tiers"] = [dict(r) for r in (await handle.conn.execute(
        text(f"SELECT {TIER_COLS} FROM lb.deposit_tiers WHERE settings_version_id = :id ORDER BY tier_no"),
        {"id": version_id},
    )).mappings().all()]
    version["increment_bands"] = [dict(r) for r in (await handle.conn.execute(
        text(f"SELECT {BAND_COLS} FROM lb.increment_bands WHERE settings_version_id = :id ORDER BY from_amount"),
        {"id": version_id},
    )).mappings().all()]
    return version


async def insert_version(handle: TxHandle, version_no: int, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.settings_versions (version_no, status, effective_from, lots_per_deposit, mpesa_limit, "
            "premium_rate, vat_rate, first_payment_pct, first_payment_hours, balance_days, reminder_offsets_h, "
            "bank_deposit_lead_days, bidder_retention_years) VALUES (:version_no, 'draft', :effective_from, "
            ":lots_per_deposit, :mpesa_limit, :premium_rate, :vat_rate, :first_payment_pct, :first_payment_hours, "
            ":balance_days, :reminder_offsets_h, :bank_deposit_lead_days, :bidder_retention_years) "
            f"RETURNING {VERSION_COLS}"
        ),
        {"version_no": version_no, **data},
    )).mappings().one()
    return dict(row)


async def update_version(handle: TxHandle, version_id: str, data: dict) -> dict | None:
    cols = [
        "effective_from", "lots_per_deposit", "mpesa_limit", "premium_rate", "vat_rate", "first_payment_pct",
        "first_payment_hours", "balance_days", "reminder_offsets_h", "bank_deposit_lead_days", "bidder_retention_years",
    ]
    sets = ", ".join(f"{c} = coalesce(:{c}, {c})" for c in cols)
    params = {c: data.get(c) for c in cols}
    params.update({"id": version_id, "v": data["row_version"]})
    row = (await handle.conn.execute(
        text(
            f"UPDATE lb.settings_versions SET {sets} WHERE id = :id AND row_version = :v AND status = 'draft' "
            f"RETURNING {VERSION_COLS}"
        ),
        params,
    )).mappings().first()
    return dict(row) if row else None


async def publish_version(handle: TxHandle, version_id: str, approval_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.settings_versions SET status = 'in_force', approval_id = :approval "
            "WHERE id = :id AND status = 'draft' RETURNING " + VERSION_COLS
        ),
        {"id": version_id, "approval": approval_id},
    )).mappings().first()
    if row:
        await handle.conn.execute(
            text("UPDATE lb.settings_versions SET status = 'superseded' WHERE status = 'in_force' AND id <> :id"),
            {"id": version_id},
        )
    return dict(row) if row else None


async def insert_tier(handle: TxHandle, version_id: str, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.deposit_tiers (settings_version_id, tier_no, valuation_max, deposit_amount, methods) "
            "VALUES (:settings_version_id, :tier_no, :valuation_max, :deposit_amount, :methods) "
            f"RETURNING {TIER_COLS}"
        ),
        {"settings_version_id": version_id, **data},
    )).mappings().one()
    return dict(row)


async def get_tier(handle: TxHandle, tier_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {TIER_COLS} FROM lb.deposit_tiers WHERE id = :id"), {"id": tier_id}
    )).mappings().first()
    return dict(row) if row else None


async def update_tier(handle: TxHandle, tier_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.deposit_tiers SET valuation_max = coalesce(:valuation_max, valuation_max), "
            "deposit_amount = coalesce(:deposit_amount, deposit_amount), methods = coalesce(:methods, methods) "
            f"WHERE id = :id AND row_version = :v RETURNING {TIER_COLS}"
        ),
        {"id": tier_id, "valuation_max": data.get("valuation_max"), "deposit_amount": data.get("deposit_amount"),
         "methods": data.get("methods"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None


async def insert_band(handle: TxHandle, version_id: str, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.increment_bands (settings_version_id, from_amount, to_amount, increment) "
            "VALUES (:settings_version_id, :from_amount, :to_amount, :increment) RETURNING " + BAND_COLS
        ),
        {"settings_version_id": version_id, **data},
    )).mappings().one()
    return dict(row)


async def get_band(handle: TxHandle, band_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {BAND_COLS} FROM lb.increment_bands WHERE id = :id"), {"id": band_id}
    )).mappings().first()
    return dict(row) if row else None


async def update_band(handle: TxHandle, band_id: str, data: dict) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.increment_bands SET from_amount = coalesce(:from_amount, from_amount), "
            "to_amount = coalesce(:to_amount, to_amount), increment = coalesce(:increment, increment) "
            f"WHERE id = :id AND row_version = :v RETURNING {BAND_COLS}"
        ),
        {"id": band_id, "from_amount": data.get("from_amount"), "to_amount": data.get("to_amount"),
         "increment": data.get("increment"), "v": data["row_version"]},
    )).mappings().first()
    return dict(row) if row else None
