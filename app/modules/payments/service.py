import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.integrations.mpesa import verify_callback_signature
from app.modules.approvals import repo as approvals_repo
from app.modules.documents import service as documents_service
from app.modules.payments import repo
from app.modules.payments.views import (
    intent_view,
    match_view,
    mpesa_transaction_view,
    payment_view,
    sanitize_statement_file,
    statement_line_view,
    transfer_view,
)

CSV_ALIASES = {
    "value_date": "value_date",
    "date": "value_date",
    "amount": "amount",
    "reference": "reference",
    "ref": "reference",
    "narrative": "narrative",
    "description": "narrative",
    "bank_txn_id": "bank_txn_id",
    "bank_ref": "bank_txn_id",
    "occurrence": "occurrence",
}


def _err(row, field: str, message: str) -> dict:
    return {"row": row, "field": field, "message": message}


def _clean_optional(value) -> str | None:
    if value is None:
        return None
    text_value = value.strip() if isinstance(value, str) else str(value).strip()
    return text_value or None


def _uuid_filter(value: str | None, name: str) -> str | None:
    if value is None or value == "":
        return None
    if not is_uuid(value):
        raise DomainError(422, "invalid_value", f"{name} must be a UUID")
    return value


# ---------------------------------------------------------------- bidder reads
async def _intent_detail(handle: TxHandle, row: dict) -> dict:
    out = intent_view(row)
    intent_id = str(row["id"])
    out["mpesa_transactions"] = [mpesa_transaction_view(t) for t in await repo.mpesa_transactions_for_intent(handle, intent_id)]
    out["payments"] = [payment_view(p) for p in await repo.payments_for_intent(handle, intent_id)]
    return out


async def list_my_intents(handle: TxHandle, page: PageParams, status: str | None = None) -> dict:
    result = await repo.list_intents(handle, page, bidder_id=str(handle.bidder["id"]), status=status or None)
    result["items"] = [intent_view(r) for r in result["items"]]
    return result


async def get_my_intent(handle: TxHandle, intent_id: str) -> dict:
    if not is_uuid(intent_id):
        raise DomainError(404, "not_found", "Payment intent not found")
    row = await repo.get_intent(handle, intent_id, bidder_id=str(handle.bidder["id"]))
    if row is None:
        raise DomainError(404, "not_found", "Payment intent not found")
    return await _intent_detail(handle, row)


async def list_my_payments(handle: TxHandle, page: PageParams, method: str | None = None) -> dict:
    result = await repo.list_payments(handle, page, bidder_id=str(handle.bidder["id"]), method=method or None)
    result["items"] = [payment_view(r) for r in result["items"]]
    return result


async def get_my_payment(handle: TxHandle, payment_id: str) -> dict:
    if not is_uuid(payment_id):
        raise DomainError(404, "not_found", "Payment not found")
    row = await repo.get_payment(handle, payment_id, bidder_id=str(handle.bidder["id"]))
    if row is None:
        raise DomainError(404, "not_found", "Payment not found")
    return payment_view(row)


async def list_my_transfers(handle: TxHandle, page: PageParams, status: str | None = None) -> dict:
    result = await repo.list_transfers(handle, page, bidder_id=str(handle.bidder["id"]), status=status or None)
    result["items"] = [transfer_view(r) for r in result["items"]]
    return result


async def get_my_transfer(handle: TxHandle, transfer_id: str) -> dict:
    if not is_uuid(transfer_id):
        raise DomainError(404, "not_found", "Bank transfer not found")
    row = await repo.get_transfer(handle, transfer_id, bidder_id=str(handle.bidder["id"]))
    if row is None:
        raise DomainError(404, "not_found", "Bank transfer not found")
    return transfer_view(row)


async def claim_bank_transfer(handle: TxHandle, payload, key: str) -> dict:
    bidder_id = str(handle.bidder["id"])
    scope = f"bank_transfer:{bidder_id}"
    if not is_uuid(payload.payment_intent_id):
        raise DomainError(404, "not_found", "Payment intent not found")
    await repo.idem_lock(handle, scope, key)
    replay_id = await repo.idem_get(handle, scope, key)
    if replay_id:
        transfer = await repo.get_transfer(handle, replay_id, bidder_id=bidder_id)
        intent = None
        if transfer and transfer.get("payment_intent_id"):
            intent = await repo.get_intent(handle, str(transfer["payment_intent_id"]), bidder_id=bidder_id)
        return {
            "replayed": True,
            "bank_transfer": transfer_view(transfer) if transfer else None,
            "payment_intent": intent_view(intent) if intent else None,
        }
    intent = await repo.get_intent(handle, payload.payment_intent_id, bidder_id=bidder_id)
    if intent is None:
        raise DomainError(404, "not_found", "Payment intent not found")
    if intent["method"] != "bank":
        raise DomainError(409, "invalid_state", "This payment intent is not a bank transfer")
    if intent["status"] in ("succeeded", "failed", "expired", "cancelled"):
        raise DomainError(409, "invalid_state", f"Payment intent is {intent['status']} and cannot be claimed")
    expected = Decimal(str(intent["amount"]))
    if payload.amount is not None:
        try:
            provided = Decimal(str(payload.amount))
        except (InvalidOperation, ValueError):
            raise DomainError(422, "amount_mismatch", "Claim amount must match the payment intent amount")
        if provided != expected:
            raise DomainError(
                422,
                "amount_mismatch",
                "Claim amount must match the payment intent amount",
                {"expected": format(expected, "f"), "provided": format(provided, "f")},
            )
    slip_document_id = None
    if payload.slip_document_id is not None:
        if not is_uuid(payload.slip_document_id) or not await repo.document_exists(handle, payload.slip_document_id):
            raise DomainError(422, "invalid_reference", "Slip document does not exist")
        slip_document_id = payload.slip_document_id
    existing = await repo.find_active_claim_for_intent(handle, str(intent["id"]))
    if existing is not None:
        raise DomainError(
            409,
            "already_exists",
            "An active bank transfer claim already exists for this payment intent",
            {"bank_transfer_id": str(existing["id"])},
        )
    transfer_id = await repo.insert_transfer(
        handle,
        {
            "payment_intent_id": str(intent["id"]),
            "bidder_id": bidder_id,
            "reference_quoted": _clean_optional(payload.reference_quoted) or intent["reference"],
            "amount": expected,
            "payer_name": _clean_optional(payload.payer_name),
            "payer_account_masked": _clean_optional(payload.payer_account_masked),
            "value_date": payload.value_date,
            "slip_document_id": slip_document_id,
        },
    )
    transfer = await repo.get_transfer(handle, transfer_id)
    await repo.idem_put(handle, scope, key, transfer_id)
    return {"replayed": False, "bank_transfer": transfer_view(transfer), "payment_intent": intent_view(intent)}


# ---------------------------------------------------------------- admin reads
async def admin_list_payments(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    method: str | None = None,
    payment_intent_id: str | None = None,
    bank_transfer_id: str | None = None,
) -> dict:
    bidder_id = _uuid_filter(bidder_id, "bidder_id")
    payment_intent_id = _uuid_filter(payment_intent_id, "payment_intent_id")
    bank_transfer_id = _uuid_filter(bank_transfer_id, "bank_transfer_id")
    result = await repo.list_payments(
        handle,
        page,
        bidder_id=bidder_id,
        method=method or None,
        payment_intent_id=payment_intent_id,
        bank_transfer_id=bank_transfer_id,
    )
    result["items"] = [payment_view(r) for r in result["items"]]
    return result


async def admin_get_payment(handle: TxHandle, payment_id: str) -> dict:
    if not is_uuid(payment_id):
        raise DomainError(404, "not_found", "Payment not found")
    row = await repo.get_payment(handle, payment_id)
    if row is None:
        raise DomainError(404, "not_found", "Payment not found")
    return payment_view(row)


async def admin_list_intents(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    status: str | None = None,
    method: str | None = None,
    purpose: str | None = None,
) -> dict:
    bidder_id = _uuid_filter(bidder_id, "bidder_id")
    result = await repo.list_intents(
        handle, page, bidder_id=bidder_id, status=status or None, method=method or None, purpose=purpose or None
    )
    result["items"] = [intent_view(r) for r in result["items"]]
    return result


async def admin_get_intent(handle: TxHandle, intent_id: str) -> dict:
    if not is_uuid(intent_id):
        raise DomainError(404, "not_found", "Payment intent not found")
    row = await repo.get_intent(handle, intent_id)
    if row is None:
        raise DomainError(404, "not_found", "Payment intent not found")
    return await _intent_detail(handle, row)


async def admin_list_transfers(
    handle: TxHandle,
    page: PageParams,
    *,
    bidder_id: str | None = None,
    status: str | None = None,
    payment_intent_id: str | None = None,
) -> dict:
    bidder_id = _uuid_filter(bidder_id, "bidder_id")
    payment_intent_id = _uuid_filter(payment_intent_id, "payment_intent_id")
    result = await repo.list_transfers(
        handle, page, bidder_id=bidder_id, status=status or None, payment_intent_id=payment_intent_id
    )
    result["items"] = [transfer_view(r) for r in result["items"]]
    return result


async def _approval_request(handle: TxHandle, approval_id: str | None) -> dict | None:
    if not approval_id:
        return None
    return await approvals_repo.get_request(handle, approval_id)


async def admin_get_transfer(handle: TxHandle, transfer_id: str) -> dict:
    if not is_uuid(transfer_id):
        raise DomainError(404, "not_found", "Bank transfer not found")
    row = await repo.get_transfer(handle, transfer_id)
    if row is None:
        raise DomainError(404, "not_found", "Bank transfer not found")
    out = transfer_view(row)
    match = await repo.get_match_by_transfer(handle, transfer_id)
    out["match"] = match_view(match) if match else None
    line = await repo.get_statement_line(handle, str(match["statement_line_id"])) if match else None
    out["statement_line"] = statement_line_view(line) if line else None
    intent = await repo.get_intent(handle, str(row["payment_intent_id"])) if row.get("payment_intent_id") else None
    out["payment_intent"] = intent_view(intent) if intent else None
    approval_ids = await repo.list_bank_transfer_approval_ids(handle, transfer_id)
    out["approvals"] = [await _approval_request(handle, aid) for aid in approval_ids]
    payment = await repo.payment_for_transfer(handle, transfer_id)
    out["payment"] = payment_view(payment) if payment else None
    return out


async def admin_list_statement_lines(
    handle: TxHandle,
    page: PageParams,
    *,
    statement_file_id: str | None = None,
    account_last4: str | None = None,
    match_status: str | None = None,
) -> dict:
    statement_file_id = _uuid_filter(statement_file_id, "statement_file_id")
    result = await repo.list_statement_lines(
        handle,
        page,
        statement_file_id=statement_file_id,
        account_last4=account_last4 or None,
        match_status=match_status or None,
    )
    result["items"] = [statement_line_view(r) for r in result["items"]]
    return result


async def admin_get_statement_line(handle: TxHandle, line_id: str) -> dict:
    if not is_uuid(line_id):
        raise DomainError(404, "not_found", "Statement line not found")
    line = await repo.get_statement_line(handle, line_id)
    if line is None:
        raise DomainError(404, "not_found", "Statement line not found")
    out = statement_line_view(line)
    match = await repo.get_match_by_line(handle, line_id)
    out["match"] = match_view(match) if match else None
    transfer = await repo.get_transfer(handle, str(match["bank_transfer_id"])) if match else None
    out["bank_transfer"] = transfer_view(transfer) if transfer else None
    return out


async def reconciliation(
    handle: TxHandle,
    page: PageParams,
    *,
    status: str | None = None,
    bank_transfer_id: str | None = None,
    statement_line_id: str | None = None,
) -> dict:
    bank_transfer_id = _uuid_filter(bank_transfer_id, "bank_transfer_id")
    statement_line_id = _uuid_filter(statement_line_id, "statement_line_id")
    result = await repo.list_matches(
        handle,
        page,
        status=status or None,
        bank_transfer_id=bank_transfer_id,
        statement_line_id=statement_line_id,
    )
    items = []
    for match in result["items"]:
        item = match_view(match)
        line = await repo.get_statement_line(handle, str(match["statement_line_id"]))
        transfer = await repo.get_transfer(handle, str(match["bank_transfer_id"]))
        item["statement_line"] = statement_line_view(line) if line else None
        item["bank_transfer"] = transfer_view(transfer) if transfer else None
        items.append(item)
    summary = await repo.reconciliation_summary(handle)
    return {"items": items, "next_cursor": result["next_cursor"], "summary": summary}


# ---------------------------------------------------------------- finance writes
async def update_query_note(handle: TxHandle, transfer_id: str, payload) -> dict:
    if not is_uuid(transfer_id):
        raise DomainError(404, "not_found", "Bank transfer not found")
    note = (payload.query_note or "").strip()
    if not note:
        raise DomainError(
            422,
            "validation_failed",
            "query_note is required",
            {"errors": [_err(None, "query_note", "query_note must not be empty")]},
        )
    row = await repo.update_transfer_query_note(handle, transfer_id, note)
    if row is None:
        raise DomainError(404, "not_found", "Bank transfer not found")
    return transfer_view(row)


async def match_transfer(handle: TxHandle, transfer_id: str, payload, key: str) -> dict:
    if not is_uuid(transfer_id):
        raise DomainError(404, "not_found", "Bank transfer not found")
    if not is_uuid(payload.statement_line_id):
        raise DomainError(404, "not_found", "Statement line not found")
    scope = f"bank_match:{transfer_id}"
    await repo.idem_lock(handle, scope, key)
    replay_id = await repo.idem_get(handle, scope, key)
    if replay_id:
        transfer = await repo.get_transfer(handle, transfer_id)
        match = await repo.get_match(handle, replay_id)
        approval_id = await repo.latest_bank_transfer_approval(handle, transfer_id)
        return {
            "bank_transfer": transfer_view(transfer) if transfer else None,
            "match": match_view(match) if match else None,
            "approval_request": await _approval_request(handle, approval_id),
        }
    transfer = await repo.get_transfer(handle, transfer_id)
    if transfer is None:
        raise DomainError(404, "not_found", "Bank transfer not found")
    line = await repo.get_statement_line(handle, payload.statement_line_id)
    if line is None:
        raise DomainError(404, "not_found", "Statement line not found")
    match_id = await repo.match_bank_transfer(handle, transfer_id, payload.statement_line_id)
    match = await repo.get_match(handle, match_id)
    approval_request = None
    if match is not None and Decimal(str(match["difference"])) == 0:
        approval_id = await repo.find_pending_bank_transfer_approval(handle, transfer_id)
        if approval_id is None:
            approval_id = await approvals_repo.insert_request(
                handle,
                {
                    "type": "bank_transfer",
                    "subject_type": "bank_transfer",
                    "subject_id": transfer_id,
                    "payload_before": None,
                    "payload_after": None,
                    "reason": f"Confirm bank transfer {transfer.get('reference_quoted') or transfer_id}",
                    "evidence_document_id": None,
                    "requested_by": handle.ctx.actor_id,
                },
            )
        approval_request = await _approval_request(handle, approval_id)
    await repo.idem_put(handle, scope, key, match_id)
    transfer = await repo.get_transfer(handle, transfer_id)
    return {
        "bank_transfer": transfer_view(transfer),
        "match": match_view(match),
        "approval_request": approval_request,
    }


async def confirm_transfer(handle: TxHandle, transfer_id: str, payload, key: str) -> dict:
    from app.modules.deposits import service as deposits_service

    if not is_uuid(transfer_id):
        raise DomainError(404, "not_found", "Bank transfer not found")
    transfer = await repo.get_transfer(handle, transfer_id)
    if transfer is None:
        raise DomainError(404, "not_found", "Bank transfer not found")
    approval_id = payload.approval_id or None
    if approval_id is not None and not is_uuid(approval_id):
        raise DomainError(422, "invalid_value", "approval_id must be a UUID")
    await repo.idem_lock(handle, f"bank_confirm:{transfer_id}", key)
    handle.ctx.approval_id = approval_id
    handle.ctx.reason = "Bank transfer confirmed"
    await bind_actor(handle)
    payment_id = await repo.confirm_bank_transfer(handle, transfer_id, approval_id)
    transfer = await repo.get_transfer(handle, transfer_id)
    payment = await repo.get_payment(handle, payment_id)
    intent = await repo.get_intent(handle, str(transfer["payment_intent_id"])) if transfer and transfer.get("payment_intent_id") else None
    deposit = None
    if intent and intent.get("purpose") == "deposit" and intent.get("deposit_id"):
        deposit = await deposits_service.admin_get_deposit(handle, str(intent["deposit_id"]))
    return {
        "bank_transfer": transfer_view(transfer),
        "payment": payment_view(payment) if payment else None,
        "deposit": deposit,
    }


# ---------------------------------------------------------------- statement import
def _parse_date_value(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        return None
    text_value = str(value).strip()
    if not text_value:
        return None
    try:
        return date.fromisoformat(text_value)
    except ValueError:
        try:
            return datetime.fromisoformat(text_value.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def _parse_amount_value(value):
    if value is None:
        return None, "Amount is required"
    if isinstance(value, Decimal):
        amount = value
    else:
        text_value = str(value).strip().replace(",", "")
        if not text_value:
            return None, "Amount is required"
        try:
            amount = Decimal(text_value)
        except (InvalidOperation, ValueError):
            return None, "Amount must be a number"
    if not amount.is_finite():
        return None, "Amount must be a number"
    if amount <= 0:
        return None, "Amount must be greater than zero"
    if amount > Decimal("999999999999.99"):
        return None, "Amount is too large"
    quantized = amount.quantize(Decimal("0.01"))
    if quantized != amount:
        return None, "Amount must have at most 2 decimal places"
    return quantized, None


def _validate_common(account_last4, raw_lines: list[dict], row_numbers: list[int] | None):
    errors: list[dict] = []
    acct = (account_last4 or "").strip() if isinstance(account_last4, str) else str(account_last4 or "").strip()
    if not re.fullmatch(r"\d{4}", acct):
        errors.append(_err(None, "account_last4", "account_last4 must be exactly 4 digits"))
    if not raw_lines:
        errors.append(_err(None, "lines", "At least one statement line is required"))
    clean: list[dict] = []
    for idx, raw in enumerate(raw_lines):
        row_no = row_numbers[idx] if row_numbers is not None else idx + 1
        row_errors: list[dict] = []
        value_date = _parse_date_value(raw.get("value_date"))
        if value_date is None:
            row_errors.append(_err(row_no, "value_date", "Value date is required and must be a valid date"))
        amount, amount_error = _parse_amount_value(raw.get("amount"))
        if amount_error:
            row_errors.append(_err(row_no, "amount", amount_error))
        occurrence = 1
        occ_raw = raw.get("occurrence")
        if occ_raw is not None and str(occ_raw).strip() != "":
            if isinstance(occ_raw, bool):
                row_errors.append(_err(row_no, "occurrence", "Occurrence must be a whole number of 1 or more"))
                occurrence = None
            else:
                try:
                    occurrence = int(str(occ_raw).strip())
                except (TypeError, ValueError):
                    row_errors.append(_err(row_no, "occurrence", "Occurrence must be a whole number of 1 or more"))
                    occurrence = None
                else:
                    if occurrence < 1:
                        row_errors.append(_err(row_no, "occurrence", "Occurrence must be 1 or more"))
                        occurrence = None
        if row_errors:
            errors.extend(row_errors)
            continue
        clean.append(
            {
                "value_date": value_date,
                "amount": amount,
                "occurrence": occurrence,
                "reference": _clean_optional(raw.get("reference")),
                "narrative": _clean_optional(raw.get("narrative")),
                "bank_txn_id": _clean_optional(raw.get("bank_txn_id")),
            }
        )
    return acct, clean, errors


async def _insert_lines(handle: TxHandle, statement_file_id: str, account_last4: str, clean_rows: list[dict]) -> tuple[int, list[dict]]:
    seen: set[str] = set()
    imported = 0
    items: list[dict] = []
    for row in clean_rows:
        line_id, is_new = await repo.import_statement_line(
            handle,
            {
                "file": statement_file_id,
                "account_last4": account_last4,
                "value_date": row["value_date"],
                "amount": row["amount"],
                "reference": row["reference"],
                "narrative": row["narrative"],
                "bank_txn_id": row["bank_txn_id"],
                "occurrence": row["occurrence"],
            },
        )
        duplicate = (not is_new) or (line_id in seen)
        if not duplicate:
            seen.add(line_id)
            imported += 1
        line = await repo.get_statement_line(handle, line_id)
        item = statement_line_view(line)
        item["duplicate"] = duplicate
        items.append(item)
    return imported, items


async def import_statement_batch(handle: TxHandle, payload) -> dict:
    errors: list[dict] = []
    if not is_uuid(payload.statement_file_id) or not await repo.document_exists(handle, payload.statement_file_id):
        errors.append(_err(None, "statement_file_id", "Statement file does not exist"))
    raw_lines = [line.model_dump() for line in payload.lines]
    acct, clean, row_errors = _validate_common(payload.account_last4, raw_lines, None)
    errors.extend(row_errors)
    if errors:
        raise DomainError(422, "validation_failed", "Statement import validation failed", {"errors": errors})
    imported, items = await _insert_lines(handle, payload.statement_file_id, acct, clean)
    return {
        "statement_file_id": payload.statement_file_id,
        "account_last4": acct,
        "imported": imported,
        "items": items,
    }


def _parse_statement_csv(data: bytes):
    if not data:
        return [], None, [_err(None, "file", "CSV file is empty")]
    try:
        text_data = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], None, [_err(None, "file", "CSV file must be UTF-8 encoded")]
    reader = csv.reader(io.StringIO(text_data))
    try:
        header = next(reader)
    except StopIteration:
        return [], None, [_err(None, "file", "CSV file has no header row")]
    except csv.Error as exc:
        return [], None, [_err(None, "file", f"CSV could not be parsed: {exc}")]
    header_map: dict[str, int] = {}
    for idx, name in enumerate(header):
        key = (name or "").strip().lower()
        target = CSV_ALIASES.get(key)
        if target and target not in header_map:
            header_map[target] = idx
    errors: list[dict] = []
    missing = [field for field in ("value_date", "amount") if field not in header_map]
    for field in missing:
        errors.append(_err(None, field, f"CSV is missing required column: {field}"))
    if missing:
        return [], None, errors
    raw_lines: list[dict] = []
    row_numbers: list[int] = []
    try:
        for row in reader:
            if not row or all((cell or "").strip() == "" for cell in row):
                continue
            raw = {}
            for target, idx in header_map.items():
                raw[target] = row[idx].strip() if idx < len(row) and row[idx] is not None else None
            raw_lines.append(raw)
            row_numbers.append(reader.line_num)
    except csv.Error as exc:
        errors.append(_err(None, "file", f"CSV could not be parsed: {exc}"))
    return raw_lines, row_numbers, errors


async def import_statement_csv(handle: TxHandle, *, data: bytes, filename: str, mime_type: str, account_last4: str) -> dict:
    raw_lines, row_numbers, parse_errors = _parse_statement_csv(data)
    acct, clean, row_errors = _validate_common(account_last4, raw_lines, row_numbers)
    errors = parse_errors + row_errors
    if errors:
        raise DomainError(422, "validation_failed", "Statement import validation failed", {"errors": errors})
    doc = await documents_service.upload_document(
        handle,
        owner_type="bank_statement",
        owner_id=handle.ctx.actor_id,
        kind="spreadsheet",
        visibility="staff",
        data=data,
        filename=filename or "statement.csv",
        mime_type=mime_type or "text/csv",
        supersedes_id=None,
    )
    imported, items = await _insert_lines(handle, str(doc["id"]), acct, clean)
    return {
        "statement_file": sanitize_statement_file(doc),
        "account_last4": acct,
        "imported": imported,
        "items": items,
    }


# ---------------------------------------------------------------- M-Pesa callback
def _normalize_msisdn(value) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.startswith("+"):
        digits = re.sub(r"\D", "", raw)
        if 8 <= len(digits) <= 15 and digits[0] != "0":
            return "+" + digits
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("254"):
        return "+" + digits
    if len(digits) == 10 and digits.startswith("0"):
        return "+254" + digits[1:]
    if len(digits) == 9 and digits[0] in "71":
        return "+254" + digits
    return None


def _parse_mpesa_callback(payload: dict) -> dict:
    cb = payload.get("Body")
    if isinstance(cb, dict):
        cb = cb.get("stkCallback")
    if not isinstance(cb, dict):
        cb = payload
    checkout = cb.get("CheckoutRequestID") or cb.get("checkout_request_id") or payload.get("CheckoutRequestID") or payload.get("checkout_request_id")
    if not checkout or not isinstance(checkout, str):
        raise ValueError("Callback payload is missing CheckoutRequestID")
    result_raw = cb.get("ResultCode", cb.get("result_code"))
    if result_raw is None:
        result_raw = payload.get("ResultCode", payload.get("result_code"))
    try:
        result_code = int(result_raw)
    except (TypeError, ValueError):
        raise ValueError("Callback payload has an invalid ResultCode")
    result_desc = cb.get("ResultDesc") or cb.get("result_desc") or payload.get("ResultDesc") or payload.get("result_desc") or ""
    meta: dict = {}
    metadata = cb.get("CallbackMetadata") or payload.get("CallbackMetadata")
    if isinstance(metadata, dict):
        items = metadata.get("Item") or metadata.get("Items") or []
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and item.get("Name") is not None:
                    meta[str(item["Name"])] = item.get("Value")

    def pick(*keys):
        for key in keys:
            if key == "__meta__":
                continue
            if key in meta and meta[key] is not None:
                return meta[key]
            if key in cb and cb[key] is not None:
                return cb[key]
            if key in payload and payload[key] is not None:
                return payload[key]
        return None

    receipt_raw = pick("MpesaReceiptNumber", "receipt", "mpesa_receipt")
    amount_raw = pick("Amount", "amount")
    phone_raw = pick("PhoneNumber", "phone", "msisdn", "msisdn_e164", "phone_number")
    receipt = str(receipt_raw).strip() if receipt_raw is not None else None
    amount = None
    if amount_raw is not None and str(amount_raw).strip() != "":
        try:
            amount = Decimal(str(amount_raw).strip().replace(",", ""))
        except (InvalidOperation, ValueError):
            raise ValueError("Callback payload has an invalid amount")
    return {
        "checkout_request_id": checkout,
        "result_code": result_code,
        "result_desc": str(result_desc),
        "receipt": receipt or None,
        "amount": amount,
        "msisdn": _normalize_msisdn(phone_raw),
    }


async def handle_mpesa_callback(handle: TxHandle, raw_body: bytes, signature: str | None, callback_token: str | None = None) -> dict:
    if not verify_callback_signature(raw_body, signature):
        raise DomainError(401, "invalid_signature", "Invalid M-Pesa callback signature")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise DomainError(400, "invalid_payload", "Callback payload is not valid JSON")
    if not isinstance(payload, dict):
        raise DomainError(400, "invalid_payload", "Callback payload must be a JSON object")
    try:
        parsed = _parse_mpesa_callback(payload)
    except ValueError as exc:
        raise DomainError(400, "invalid_payload", str(exc))
    checkout = parsed["checkout_request_id"]
    if not callback_token:
        raise DomainError(401, "callback_token_required", "Payment callback token is required")
    intent_id = await repo.intent_for_callback_token(handle, callback_token)
    if intent_id is None:
        raise DomainError(404, "not_found", "Unknown payment callback token")
    mapped_intent_id = await repo.stk_intent_for_checkout(handle, checkout)
    if mapped_intent_id is not None and mapped_intent_id != intent_id:
        raise DomainError(409, "callback_mismatch", "Checkout request does not belong to this payment intent")
    intent = await repo.get_intent(handle, intent_id)
    if intent is None:
        raise DomainError(404, "not_found", "Payment intent not found")
    if parsed["result_code"] == 0:
        if not parsed["receipt"]:
            raise DomainError(400, "invalid_payload", "Callback payload is missing the M-Pesa receipt")
        if parsed["amount"] is None or parsed["amount"] <= 0:
            raise DomainError(400, "invalid_payload", "Callback payload is missing a valid amount")
        msisdn = parsed["msisdn"] or intent.get("msisdn_e164")
        if not msisdn:
            raise DomainError(400, "invalid_payload", "Callback payload is missing the mobile number")
        payment_id = await repo.confirm_mpesa(
            handle,
            intent_id,
            parsed["receipt"],
            checkout,
            msisdn,
            parsed["amount"],
            json.dumps(payload),
        )
        return {"received": True, "payment_intent_id": str(intent_id), "payment_id": str(payment_id)}
    failure_reason = parsed["result_desc"] or "M-Pesa payment failed"
    await repo.fail_intent_if_not_succeeded(handle, intent_id, failure_reason)
    current = await repo.get_intent(handle, intent_id)
    return {"received": True, "payment_intent_id": str(intent_id), "status": current["status"] if current else "failed"}


def _parse_paybill_callback(payload: dict) -> dict:
    receipt = payload.get("TransID") or payload.get("mpesa_receipt") or payload.get("receipt")
    account = payload.get("BillRefNumber") or payload.get("account_reference") or payload.get("AccountReference")
    amount_raw = payload.get("TransAmount", payload.get("amount"))
    phone = payload.get("MSISDN") or payload.get("msisdn") or payload.get("PhoneNumber")
    if not receipt or not account or amount_raw is None or not phone:
        raise DomainError(400, "invalid_payload", "Paybill callback is missing receipt, account reference, amount, or mobile number")
    try:
        amount = Decimal(str(amount_raw).replace(",", ""))
    except (InvalidOperation, ValueError):
        raise DomainError(400, "invalid_payload", "Paybill callback has an invalid amount")
    return {"receipt": str(receipt), "account_reference": str(account), "amount": amount, "msisdn": _normalize_msisdn(phone) or str(phone)}


async def handle_paybill_callback(handle: TxHandle, raw_body: bytes, signature: str | None, callback_token: str | None = None) -> dict:
    if not verify_callback_signature(raw_body, signature):
        raise DomainError(401, "invalid_signature", "Invalid M-Pesa callback signature")
    if not callback_token:
        raise DomainError(401, "callback_token_required", "Payment callback token is required")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
        parsed = _parse_paybill_callback(payload)
    except (UnicodeDecodeError, ValueError):
        raise DomainError(400, "invalid_payload", "Paybill callback is not valid JSON")
    intent_id = await repo.intent_for_callback_token(handle, callback_token)
    if intent_id is None:
        raise DomainError(404, "not_found", "Unknown payment callback token")
    intent = await repo.get_intent(handle, intent_id)
    if intent is None or intent["reference"] != parsed["account_reference"]:
        raise DomainError(409, "callback_mismatch", "Paybill account reference does not belong to this payment intent")
    payment_id = await repo.confirm_paybill(handle, intent_id, parsed["receipt"], parsed["msisdn"], parsed["amount"], parsed["account_reference"], json.dumps(payload))
    return {"received": True, "payment_intent_id": intent_id, "payment_id": payment_id}
