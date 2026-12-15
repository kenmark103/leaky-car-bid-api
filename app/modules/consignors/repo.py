from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

CONSIGNOR_COLS = (
    "id, name, type, contact_name, phone, statement_email, reference_format, status, deactivated_at, "
    "deactivated_by, deactivation_reason, created_at, created_by, updated_at, updated_by, row_version"
)
TERM_COLS = (
    "id, consignor_id, rate_pct, effective_from, effective_to, agreement_document_id, status, approval_id, "
    "created_at, created_by, updated_at, updated_by, row_version"
)
BANK_COLS = (
    "id, consignor_id, bank_name, branch, account_name, account_last4, letter_document_id, effective_from, "
    "status, approval_id, created_at, created_by, updated_at, updated_by, row_version"
)

EDITABLE = ["name", "type", "contact_name", "phone", "statement_email", "reference_format"]


async def insert_consignor(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.consignors (name, type, contact_name, phone, statement_email, reference_format, status) "
            "VALUES (:name, :type, :contact_name, :phone, :statement_email, :reference_format, 'active') "
            f"RETURNING {CONSIGNOR_COLS}"
        ),
        data,
    )).mappings().one()
    return dict(row)


async def get_consignor(handle: TxHandle, consignor_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {CONSIGNOR_COLS} FROM lb.consignors WHERE id = :id"), {"id": consignor_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_consignors(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("status = :status")
        params["status"] = status
    if q:
        where.append("(name ILIKE :q OR coalesce(contact_name, '') ILIKE :q OR coalesce(phone, '') ILIKE :q OR coalesce(statement_email::text, '') ILIKE :q)")
        params["q"] = f"%{q}%"
    rows = (await handle.conn.execute(
        text(f"SELECT {CONSIGNOR_COLS} FROM lb.consignors WHERE " + " AND ".join(where) + " ORDER BY created_at DESC, id LIMIT :limit OFFSET :offset"),
        params,
    )).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_consignor(handle: TxHandle, consignor_id: str, data: dict) -> dict | None:
    sets = ", ".join(f"{c} = coalesce(:{c}, {c})" for c in EDITABLE)
    params = {c: data.get(c) for c in EDITABLE}
    params.update({"id": consignor_id, "v": data["row_version"]})
    row = (await handle.conn.execute(
        text(f"UPDATE lb.consignors SET {sets} WHERE id = :id AND row_version = :v RETURNING id"),
        params,
    )).mappings().first()
    return await get_consignor(handle, consignor_id) if row else None


async def deactivate_consignor(handle: TxHandle, consignor_id: str, actor_id: str, reason: str, row_version: int | None) -> dict | None:
    sql = (
        "UPDATE lb.consignors SET status = 'deactivated', deactivated_at = now(), deactivated_by = :actor, "
        "deactivation_reason = :reason WHERE id = :id AND status = 'active'"
    )
    params: dict = {"id": consignor_id, "actor": actor_id, "reason": reason}
    if row_version is not None:
        sql += " AND row_version = :v"
        params["v"] = row_version
    row = (await handle.conn.execute(text(sql + " RETURNING id"), params)).mappings().first()
    return await get_consignor(handle, consignor_id) if row else None


async def insert_term(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.consignor_commission_terms (consignor_id, rate_pct, effective_from, effective_to, "
            "agreement_document_id, status) VALUES (CAST(:consignor_id AS uuid), :rate_pct, :effective_from, "
            ":effective_to, CAST(:agreement_document_id AS uuid), 'pending') RETURNING id"
        ),
        data,
    )).mappings().one()
    return await get_term(handle, str(row["id"]))


async def get_term(handle: TxHandle, term_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {TERM_COLS} FROM lb.consignor_commission_terms WHERE id = :id"), {"id": term_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_terms(handle: TxHandle, consignor_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {TERM_COLS} FROM lb.consignor_commission_terms WHERE consignor_id = :id ORDER BY effective_from DESC, created_at DESC, id"),
        {"id": consignor_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def supersede_terms(handle: TxHandle, consignor_id: str, except_id: str) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.consignor_commission_terms SET status = 'superseded' "
            "WHERE consignor_id = :consignor AND status = 'in_force' AND id <> :except"
        ),
        {"consignor": consignor_id, "except": except_id},
    )


async def activate_term(handle: TxHandle, term_id: str, approval_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.consignor_commission_terms SET status = 'in_force', approval_id = CAST(:approval AS uuid) "
            "WHERE id = :id AND status = 'pending' RETURNING id"
        ),
        {"id": term_id, "approval": approval_id},
    )).mappings().first()
    return await get_term(handle, term_id) if row else None


async def reject_term(handle: TxHandle, term_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("UPDATE lb.consignor_commission_terms SET status = 'rejected' WHERE id = :id AND status = 'pending' RETURNING id"),
        {"id": term_id},
    )).mappings().first()
    return await get_term(handle, term_id) if row else None


async def insert_bank(handle: TxHandle, data: dict) -> dict:
    row = (await handle.conn.execute(
        text(
            "INSERT INTO lb.consignor_bank_accounts (consignor_id, bank_name, branch, account_name, account_number_enc, "
            "account_last4, letter_document_id, effective_from, status) VALUES (CAST(:consignor_id AS uuid), :bank_name, "
            ":branch, :account_name, :account_number_enc, :account_last4, CAST(:letter_document_id AS uuid), "
            ":effective_from, 'pending') RETURNING id"
        ),
        data,
    )).mappings().one()
    return await get_bank(handle, str(row["id"]))


async def get_bank(handle: TxHandle, bank_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(f"SELECT {BANK_COLS} FROM lb.consignor_bank_accounts WHERE id = :id"), {"id": bank_id}
    )).mappings().first()
    return dict(row) if row else None


async def list_banks(handle: TxHandle, consignor_id: str) -> list[dict]:
    rows = (await handle.conn.execute(
        text(f"SELECT {BANK_COLS} FROM lb.consignor_bank_accounts WHERE consignor_id = :id ORDER BY created_at DESC, id"),
        {"id": consignor_id},
    )).mappings().all()
    return [dict(r) for r in rows]


async def supersede_banks(handle: TxHandle, consignor_id: str, except_id: str) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.consignor_bank_accounts SET status = 'superseded' "
            "WHERE consignor_id = :consignor AND status = 'in_force' AND id <> :except"
        ),
        {"consignor": consignor_id, "except": except_id},
    )


async def activate_bank(handle: TxHandle, bank_id: str, approval_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text(
            "UPDATE lb.consignor_bank_accounts SET status = 'in_force', approval_id = CAST(:approval AS uuid) "
            "WHERE id = :id AND status = 'pending' RETURNING id"
        ),
        {"id": bank_id, "approval": approval_id},
    )).mappings().first()
    return await get_bank(handle, bank_id) if row else None


async def reject_bank(handle: TxHandle, bank_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("UPDATE lb.consignor_bank_accounts SET status = 'rejected' WHERE id = :id AND status = 'pending' RETURNING id"),
        {"id": bank_id},
    )).mappings().first()
    return await get_bank(handle, bank_id) if row else None


async def get_document_owner(handle: TxHandle, document_id: str) -> dict | None:
    row = (await handle.conn.execute(
        text("SELECT id, owner_type, owner_id, kind FROM lb.documents WHERE id = :id"), {"id": document_id}
    )).mappings().first()
    return dict(row) if row else None
