from sqlalchemy import text

from app.core.deps import TxHandle
from app.core.pagination import PageParams, paginate

INTENT_COLS = (
    "id, bidder_id, purpose, deposit_id, sale_id, amount, method, msisdn_e164, reference, callback_token, status, expires_at, "
    "failure_reason, created_at, created_by, updated_at, updated_by, row_version"
)
PAYMENT_COLS = (
    "id, bidder_id, payment_intent_id, method, amount, source_msisdn_e164, source_account_masked, mpesa_transaction_id, "
    "bank_transfer_id, confirmed_at, ledger_transaction_id, created_at"
)
MPESA_TX_COLS = (
    "id, payment_intent_id, refund_attempt_id, kind, merchant_request_id, checkout_request_id, mpesa_receipt, "
    "msisdn_e164, amount, account_reference, result_code, result_desc, transaction_time, received_at, created_at"
)
TRANSFER_COLS = (
    "id, payment_intent_id, bidder_id, reference_quoted, amount, payer_name, payer_account_masked, value_date, "
    "slip_document_id, status, query_note, approval_id, confirmed_at, created_at, created_by, updated_at, updated_by, row_version"
)
STATEMENT_LINE_COLS = (
    "id, statement_file_id, account_last4, value_date, amount, reference, narrative, bank_txn_id, imported_at, "
    "imported_by, created_at"
)
MATCH_COLS = (
    "id, statement_line_id, bank_transfer_id, matched_amount, difference, status, resolution_note, matched_by, "
    "matched_at, approval_id, created_at, created_by, updated_at, updated_by, row_version"
)


def _prefixed(cols: str, alias: str) -> str:
    return ", ".join(f"{alias}.{c.strip()}" for c in cols.split(","))


# ---------------------------------------------------------------- payment intents
async def get_intent(handle: TxHandle, intent_id: str, bidder_id: str | None = None) -> dict | None:
    sql = f"SELECT {INTENT_COLS} FROM lb.payment_intents WHERE id = CAST(:id AS uuid)"
    params: dict = {"id": intent_id}
    if bidder_id is not None:
        sql += " AND bidder_id = CAST(:bidder_id AS uuid)"
        params["bidder_id"] = bidder_id
    row = (await handle.conn.execute(text(sql), params)).mappings().first()
    return dict(row) if row else None


async def list_intents(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    status: str | None = None,
    method: str | None = None,
    purpose: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if bidder_id:
        where.append("bidder_id = CAST(:bidder_id AS uuid)")
        params["bidder_id"] = bidder_id
    if status:
        where.append("status = :status")
        params["status"] = status
    if method:
        where.append("method = :method")
        params["method"] = method
    if purpose:
        where.append("purpose = :purpose")
        params["purpose"] = purpose
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {INTENT_COLS} FROM lb.payment_intents WHERE "
                + " AND ".join(where)
                + " ORDER BY created_at DESC, id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def update_intent_status(handle: TxHandle, intent_id: str, status: str, failure_reason: str | None = None) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "UPDATE lb.payment_intents SET status = :status, failure_reason = :failure_reason "
                f"WHERE id = CAST(:id AS uuid) RETURNING {INTENT_COLS}"
            ),
            {"id": intent_id, "status": status, "failure_reason": failure_reason},
        )
    ).mappings().first()
    return dict(row) if row else None


async def intent_for_callback_token(handle: TxHandle, token: str) -> str | None:
    value = (await handle.conn.execute(
        text("SELECT id FROM lb.payment_intents WHERE callback_token = :token"), {"token": token}
    )).scalar()
    return str(value) if value else None


async def fail_intent_if_not_succeeded(handle: TxHandle, intent_id: str, reason: str) -> None:
    await handle.conn.execute(
        text(
            "UPDATE lb.payment_intents SET status = 'failed', failure_reason = :reason "
            "WHERE id = CAST(:id AS uuid) AND status <> 'succeeded'"
        ),
        {"id": intent_id, "reason": reason},
    )


async def mpesa_transactions_for_intent(handle: TxHandle, intent_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {MPESA_TX_COLS} FROM lb.mpesa_transactions WHERE payment_intent_id = CAST(:id AS uuid) "
                "ORDER BY received_at DESC, id"
            ),
            {"id": intent_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- payments
async def get_payment(handle: TxHandle, payment_id: str, bidder_id: str | None = None) -> dict | None:
    sql = f"SELECT {PAYMENT_COLS} FROM lb.payments WHERE id = CAST(:id AS uuid)"
    params: dict = {"id": payment_id}
    if bidder_id is not None:
        sql += " AND bidder_id = CAST(:bidder_id AS uuid)"
        params["bidder_id"] = bidder_id
    row = (await handle.conn.execute(text(sql), params)).mappings().first()
    return dict(row) if row else None


async def list_payments(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    method: str | None = None,
    payment_intent_id: str | None = None,
    bank_transfer_id: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if bidder_id:
        where.append("bidder_id = CAST(:bidder_id AS uuid)")
        params["bidder_id"] = bidder_id
    if method:
        where.append("method = :method")
        params["method"] = method
    if payment_intent_id:
        where.append("payment_intent_id = CAST(:payment_intent_id AS uuid)")
        params["payment_intent_id"] = payment_intent_id
    if bank_transfer_id:
        where.append("bank_transfer_id = CAST(:bank_transfer_id AS uuid)")
        params["bank_transfer_id"] = bank_transfer_id
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {PAYMENT_COLS} FROM lb.payments WHERE "
                + " AND ".join(where)
                + " ORDER BY confirmed_at DESC, id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def payments_for_intent(handle: TxHandle, intent_id: str) -> list[dict]:
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {PAYMENT_COLS} FROM lb.payments WHERE payment_intent_id = CAST(:id AS uuid) "
                "ORDER BY confirmed_at DESC, id"
            ),
            {"id": intent_id},
        )
    ).mappings().all()
    return [dict(r) for r in rows]


async def payment_for_transfer(handle: TxHandle, transfer_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {PAYMENT_COLS} FROM lb.payments WHERE bank_transfer_id = CAST(:id AS uuid)"),
            {"id": transfer_id},
        )
    ).mappings().first()
    return dict(row) if row else None


# ---------------------------------------------------------------- bank transfers
async def get_transfer(handle: TxHandle, transfer_id: str, bidder_id: str | None = None) -> dict | None:
    sql = f"SELECT {TRANSFER_COLS} FROM lb.bank_transfers WHERE id = CAST(:id AS uuid)"
    params: dict = {"id": transfer_id}
    if bidder_id is not None:
        sql += " AND bidder_id = CAST(:bidder_id AS uuid)"
        params["bidder_id"] = bidder_id
    row = (await handle.conn.execute(text(sql), params)).mappings().first()
    return dict(row) if row else None


async def list_transfers(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    status: str | None = None,
    payment_intent_id: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if bidder_id:
        where.append("bidder_id = CAST(:bidder_id AS uuid)")
        params["bidder_id"] = bidder_id
    if status:
        where.append("status = :status")
        params["status"] = status
    if payment_intent_id:
        where.append("payment_intent_id = CAST(:payment_intent_id AS uuid)")
        params["payment_intent_id"] = payment_intent_id
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {TRANSFER_COLS} FROM lb.bank_transfers WHERE "
                + " AND ".join(where)
                + " ORDER BY created_at DESC, id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def find_active_claim_for_intent(handle: TxHandle, intent_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                "SELECT id, status FROM lb.bank_transfers WHERE payment_intent_id = CAST(:id AS uuid) "
                "AND status <> 'rejected' ORDER BY created_at DESC LIMIT 1"
            ),
            {"id": intent_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def insert_transfer(handle: TxHandle, data: dict) -> str:
    row = (
        await handle.conn.execute(
            text(
                "INSERT INTO lb.bank_transfers (payment_intent_id, bidder_id, reference_quoted, amount, payer_name, "
                "payer_account_masked, value_date, slip_document_id, status) VALUES (CAST(:payment_intent_id AS uuid), "
                "CAST(:bidder_id AS uuid), :reference_quoted, CAST(:amount AS numeric), :payer_name, :payer_account_masked, "
                f"CAST(:value_date AS date), CAST(:slip_document_id AS uuid), 'reported') RETURNING {TRANSFER_COLS}"
            ),
            data,
        )
    ).mappings().one()
    return str(row["id"])


async def update_transfer_query_note(handle: TxHandle, transfer_id: str, note: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(
                f"UPDATE lb.bank_transfers SET query_note = :note WHERE id = CAST(:id AS uuid) RETURNING {TRANSFER_COLS}"
            ),
            {"id": transfer_id, "note": note},
        )
    ).mappings().first()
    return dict(row) if row else None


async def document_exists(handle: TxHandle, document_id: str) -> bool:
    value = (
        await handle.conn.execute(
            text("SELECT 1 FROM lb.documents WHERE id = CAST(:id AS uuid)"), {"id": document_id}
        )
    ).scalar()
    return bool(value)


# ---------------------------------------------------------------- API idempotency + STK mapping
async def idem_lock(handle: TxHandle, scope: str, key: str) -> None:
    await handle.conn.execute(text("SELECT lb.api_idem_lock(:scope, :key)"), {"scope": scope, "key": key})


async def idem_get(handle: TxHandle, scope: str, key: str) -> str | None:
    value = (
        await handle.conn.execute(text("SELECT lb.api_idem_get(:scope, :key)"), {"scope": scope, "key": key})
    ).scalar()
    return str(value) if value else None


async def idem_put(handle: TxHandle, scope: str, key: str, resource_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_idem_put(:scope, :key, CAST(:resource AS uuid))"),
        {"scope": scope, "key": key, "resource": resource_id},
    )


async def register_stk_checkout(handle: TxHandle, intent_id: str, merchant_request_id: str | None, checkout_request_id: str) -> None:
    await handle.conn.execute(
        text("SELECT lb.api_register_stk_checkout(CAST(:intent AS uuid), CAST(:merchant AS text), CAST(:checkout AS text))"),
        {"intent": intent_id, "merchant": merchant_request_id, "checkout": checkout_request_id},
    )


async def stk_intent_for_checkout(handle: TxHandle, checkout_request_id: str) -> str | None:
    value = (
        await handle.conn.execute(
            text("SELECT lb.api_stk_intent(CAST(:checkout AS text))"), {"checkout": checkout_request_id}
        )
    ).scalar()
    return str(value) if value else None


async def paybill_intent_for_reference(handle: TxHandle, reference: str) -> str | None:
    value = (await handle.conn.execute(
        text("SELECT id FROM lb.payment_intents WHERE reference = :reference AND method IN ('paybill', 'mpesa_stk')"),
        {"reference": reference},
    )).scalar()
    return str(value) if value else None


async def confirm_paybill(handle: TxHandle, intent_id: str, receipt: str, msisdn: str, amount, account_reference: str, raw_json: str) -> str:
    row = (await handle.conn.execute(text(
        "SELECT lb.confirm_paybill(CAST(:intent AS uuid), :receipt, :msisdn, CAST(:amount AS numeric), :account_reference, CAST(:raw AS jsonb)) AS payment_id"
    ), {"intent": intent_id, "receipt": receipt, "msisdn": msisdn, "amount": amount, "account_reference": account_reference, "raw": raw_json})).mappings().one()
    return str(row["payment_id"])


# ---------------------------------------------------------------- money DB functions
async def confirm_mpesa(
    handle: TxHandle,
    intent_id: str,
    receipt: str,
    checkout_request_id: str,
    msisdn: str,
    amount,
    raw_json: str,
) -> str:
    row = (
        await handle.conn.execute(
            text(
                "SELECT lb.confirm_mpesa(CAST(:intent AS uuid), CAST(:receipt AS text), CAST(:checkout AS text), "
                "CAST(:msisdn AS text), CAST(:amount AS numeric), CAST(:raw AS jsonb)) AS payment_id"
            ),
            {
                "intent": intent_id,
                "receipt": receipt,
                "checkout": checkout_request_id,
                "msisdn": msisdn,
                "amount": amount,
                "raw": raw_json,
            },
        )
    ).mappings().one()
    return str(row["payment_id"])


async def match_bank_transfer(handle: TxHandle, transfer_id: str, statement_line_id: str) -> str:
    value = (
        await handle.conn.execute(
            text("SELECT lb.match_bank_transfer(CAST(:transfer AS uuid), CAST(:line AS uuid))"),
            {"transfer": transfer_id, "line": statement_line_id},
        )
    ).scalar()
    return str(value)


async def confirm_bank_transfer(handle: TxHandle, transfer_id: str, approval_id: str | None) -> str:
    value = (
        await handle.conn.execute(
            text("SELECT lb.confirm_bank_transfer(CAST(:transfer AS uuid), CAST(:approval AS uuid))"),
            {"transfer": transfer_id, "approval": approval_id},
        )
    ).scalar()
    return str(value)


# ---------------------------------------------------------------- approvals lookups
async def find_pending_bank_transfer_approval(handle: TxHandle, transfer_id: str) -> str | None:
    value = (
        await handle.conn.execute(
            text(
                "SELECT id FROM lb.approval_requests WHERE type = 'bank_transfer' AND subject_id = CAST(:id AS uuid) "
                "AND status = 'pending' ORDER BY requested_at DESC, id DESC LIMIT 1"
            ),
            {"id": transfer_id},
        )
    ).scalar()
    return str(value) if value else None


async def latest_bank_transfer_approval(handle: TxHandle, transfer_id: str) -> str | None:
    value = (
        await handle.conn.execute(
            text(
                "SELECT id FROM lb.approval_requests WHERE type = 'bank_transfer' AND subject_id = CAST(:id AS uuid) "
                "ORDER BY requested_at DESC, id DESC LIMIT 1"
            ),
            {"id": transfer_id},
        )
    ).scalar()
    return str(value) if value else None


async def list_bank_transfer_approval_ids(handle: TxHandle, transfer_id: str) -> list[str]:
    rows = (
        await handle.conn.execute(
            text(
                "SELECT id FROM lb.approval_requests WHERE type = 'bank_transfer' AND subject_id = CAST(:id AS uuid) "
                "ORDER BY requested_at DESC, id DESC"
            ),
            {"id": transfer_id},
        )
    ).scalars().all()
    return [str(r) for r in rows]


# ---------------------------------------------------------------- statement lines + reconciliation
async def import_statement_line(handle: TxHandle, params: dict) -> tuple[str, bool]:
    row = (
        await handle.conn.execute(
            text(
                "SELECT lb.import_statement_line(CAST(:file AS uuid), CAST(:account_last4 AS text), "
                "CAST(:value_date AS date), CAST(:amount AS numeric), CAST(:reference AS text), "
                "CAST(:narrative AS text), CAST(:bank_txn_id AS text), CAST(:occurrence AS integer)) AS line_id"
            ),
            params,
        )
    ).mappings().one()
    line_id = str(row["line_id"])
    is_new = (
        await handle.conn.execute(
            text("SELECT created_at = now() AS is_new FROM lb.bank_statement_lines WHERE id = CAST(:id AS uuid)"),
            {"id": line_id},
        )
    ).scalar()
    return line_id, bool(is_new)


async def get_statement_line(handle: TxHandle, line_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {STATEMENT_LINE_COLS} FROM lb.bank_statement_lines WHERE id = CAST(:id AS uuid)"),
            {"id": line_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def list_statement_lines(
    handle: TxHandle,
    page: PageParams,
    *,
    statement_file_id: str | None = None,
    account_last4: str | None = None,
    match_status: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if statement_file_id:
        where.append("l.statement_file_id = CAST(:statement_file_id AS uuid)")
        params["statement_file_id"] = statement_file_id
    if account_last4:
        where.append("l.account_last4 = :account_last4")
        params["account_last4"] = account_last4
    if match_status:
        if match_status == "unmatched":
            where.append("m.id IS NULL")
        else:
            where.append("m.status = :match_status")
            params["match_status"] = match_status
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {_prefixed(STATEMENT_LINE_COLS, 'l')}, m.id AS match_id, m.status AS match_status "
                "FROM lb.bank_statement_lines l LEFT JOIN lb.reconciliation_matches m ON m.statement_line_id = l.id "
                "WHERE " + " AND ".join(where) + " ORDER BY l.value_date DESC, l.created_at DESC, l.id "
                "LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def get_match(handle: TxHandle, match_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {MATCH_COLS} FROM lb.reconciliation_matches WHERE id = CAST(:id AS uuid)"),
            {"id": match_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_match_by_transfer(handle: TxHandle, transfer_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {MATCH_COLS} FROM lb.reconciliation_matches WHERE bank_transfer_id = CAST(:id AS uuid)"),
            {"id": transfer_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def get_match_by_line(handle: TxHandle, line_id: str) -> dict | None:
    row = (
        await handle.conn.execute(
            text(f"SELECT {MATCH_COLS} FROM lb.reconciliation_matches WHERE statement_line_id = CAST(:id AS uuid)"),
            {"id": line_id},
        )
    ).mappings().first()
    return dict(row) if row else None


async def list_matches(
    handle: TxHandle,
    page: PageParams,
    *,
    status: str | None = None,
    bank_transfer_id: str | None = None,
    statement_line_id: str | None = None,
) -> dict:
    where = ["TRUE"]
    params: dict = {"limit": page.limit + 1, "offset": page.offset}
    if status:
        where.append("status = :status")
        params["status"] = status
    if bank_transfer_id:
        where.append("bank_transfer_id = CAST(:bank_transfer_id AS uuid)")
        params["bank_transfer_id"] = bank_transfer_id
    if statement_line_id:
        where.append("statement_line_id = CAST(:statement_line_id AS uuid)")
        params["statement_line_id"] = statement_line_id
    rows = (
        await handle.conn.execute(
            text(
                f"SELECT {MATCH_COLS} FROM lb.reconciliation_matches WHERE "
                + " AND ".join(where)
                + " ORDER BY matched_at DESC, id LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).mappings().all()
    return paginate([dict(r) for r in rows], page)


async def reconciliation_summary(handle: TxHandle) -> dict:
    row = (
        await handle.conn.execute(
            text(
                "SELECT "
                "(SELECT count(*) FROM lb.bank_statement_lines l WHERE NOT EXISTS "
                "  (SELECT 1 FROM lb.reconciliation_matches m WHERE m.statement_line_id = l.id)) AS unmatched_statement_lines, "
                "(SELECT count(*) FROM lb.bank_transfers t WHERE t.status IN ('reported', 'queried')) AS open_transfers, "
                "(SELECT count(*) FROM lb.reconciliation_matches m WHERE m.status = 'matched' AND NOT EXISTS "
                "  (SELECT 1 FROM lb.payments p WHERE p.bank_transfer_id = m.bank_transfer_id)) AS matched_awaiting_confirmation, "
                "(SELECT count(*) FROM lb.reconciliation_matches m WHERE m.status = 'discrepancy') AS discrepancies, "
                "(SELECT count(*) FROM lb.bank_statement_lines) AS total_statement_lines, "
                "(SELECT count(*) FROM lb.bank_transfers) AS total_transfers, "
                "(SELECT count(*) FROM lb.payments WHERE method = 'bank') AS confirmed_transfers"
            )
        )
    ).mappings().one()
    return {k: int(v or 0) for k, v in dict(row).items()}
