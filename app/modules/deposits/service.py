import re
from decimal import Decimal

from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.integrations.mpesa import get_mpesa
from app.modules.deposits import repo
from app.modules.payments import repo as payments_repo
from app.modules.payments.views import intent_view, payment_view

E164_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")
STK_KEYS = ("merchant_request_id", "checkout_request_id", "customer_message", "response_code")


def _err(field: str, message: str) -> dict:
    return {"row": None, "field": field, "message": message}


def _uuid_filter(value: str | None, name: str) -> str | None:
    if value is None or value == "":
        return None
    if not is_uuid(value):
        raise DomainError(422, "invalid_value", f"{name} must be a UUID")
    return value


def _summary_view(row: dict) -> dict:
    out = dict(row)
    lots_covered = int(out.get("lots_covered") or 0)
    lots_held = int(out.get("lots_held") or 0)
    out["lots_held"] = lots_held
    out["lots_remaining"] = max(lots_covered - lots_held, 0)
    out["usage_label"] = f"{lots_held} of {lots_covered} lots in use"
    return out


async def _detail(handle: TxHandle, row: dict) -> dict:
    out = _summary_view(row)
    deposit_id = str(row["id"])
    out["holds"] = await repo.holds_for_deposit(handle, deposit_id)
    out["payment_intents"] = [intent_view(r) for r in await repo.intents_for_deposit(handle, deposit_id)]
    out["payments"] = [payment_view(r) for r in await repo.payments_for_deposit(handle, deposit_id)]
    return out


def _resolve_msisdn(value: str | None, fallback: str | None) -> str:
    raw = value.strip() if isinstance(value, str) else ""
    if not raw:
        raw = (fallback or "").strip()
    if not raw:
        raise DomainError(
            422,
            "validation_failed",
            "an M-Pesa mobile number is required",
            {"errors": [_err("msisdn_e164", "an M-Pesa mobile number is required")]},
        )
    if not E164_RE.fullmatch(raw):
        raise DomainError(
            422,
            "validation_failed",
            "mobile number must be in international E.164 format",
            {"errors": [_err("msisdn_e164", "mobile number must be in international E.164 format")]},
        )
    return raw


async def _resolve_tier(handle: TxHandle, ctx: dict) -> dict | None:
    version_id = str(ctx["settings_version_id"])
    tier = None
    if ctx.get("deposit_tier_id") is not None:
        tier = await repo.get_tier_for_version(handle, str(ctx["deposit_tier_id"]), version_id)
    if tier is None:
        tier = await repo.get_valuation_tier(handle, version_id, ctx.get("valuation_amount"))
    return tier


async def _owned_deposit(handle: TxHandle, deposit_id: str, bidder_id: str) -> dict:
    if not is_uuid(deposit_id):
        raise DomainError(404, "not_found", "Deposit not found")
    row = await repo.get_deposit(handle, deposit_id, bidder_id=bidder_id)
    if row is None:
        raise DomainError(404, "not_found", "Deposit not found")
    return row


# ---------------------------------------------------------------- public quote
async def quote_for_lot(handle: TxHandle, lot_id: str) -> dict:
    if not is_uuid(lot_id):
        raise DomainError(404, "not_found", "Lot not found")
    ctx = await repo.get_lot_context(handle, lot_id)
    if (
        ctx is None
        or ctx["auction_status"] not in ("published", "live", "paused")
        or ctx["lot_status"] in ("withdrawn", "cancelled")
        or ctx["listing_discarded_at"] is not None
        or ctx["listing_status"] == "withdrawn"
    ):
        raise DomainError(404, "not_found", "Lot not found")
    tier = await _resolve_tier(handle, ctx)
    if tier is None:
        raise DomainError(409, "invalid_state", "No deposit tier is configured for this lot")
    now = await repo.db_now(handle)
    methods = [str(m) for m in (tier.get("methods") or [])]
    mpesa_deadline = ctx.get("mpesa_deposit_deadline")
    bank_deadline = ctx.get("bank_deposit_deadline")
    mpesa_open = "mpesa" in methods and (mpesa_deadline is None or now <= mpesa_deadline)
    bank_open = "bank" in methods and (bank_deadline is None or now <= bank_deadline)
    return {
        "lot_id": str(ctx["lot_id"]),
        "lot_number": ctx["lot_number"],
        "lot_status": ctx["lot_status"],
        "listing_id": str(ctx["listing_id"]),
        "auction_id": str(ctx["auction_id"]),
        "auction_name": ctx["auction_name"],
        "auction_date": ctx["auction_date"],
        "auction_status": ctx["auction_status"],
        "auction": {
            "id": str(ctx["auction_id"]),
            "name": ctx["auction_name"],
            "auction_date": ctx["auction_date"],
            "status": ctx["auction_status"],
        },
        "vehicle": {
            "id": str(ctx["vehicle_id"]),
            "make_name": ctx["make_name"],
            "model_name": ctx["model_name"],
            "year_of_manufacture": ctx["year_of_manufacture"],
            "colour": ctx["colour"],
        },
        "tier": {
            "id": str(tier["id"]),
            "tier_no": tier["tier_no"],
            "valuation_max": tier["valuation_max"],
            "deposit_amount": tier["deposit_amount"],
        },
        "tier_id": str(tier["id"]),
        "deposit_amount": tier["deposit_amount"],
        "methods": methods,
        "lots_covered": ctx["lots_per_deposit"],
        "mpesa_deposit_deadline": mpesa_deadline,
        "bank_deposit_deadline": bank_deadline,
        "mpesa_open": mpesa_open,
        "bank_open": bank_open,
        "server_time": now,
    }


# ---------------------------------------------------------------- bidder deposits
async def create_deposit_for_lot(handle: TxHandle, payload, key: str) -> dict:
    bidder_id = str(handle.bidder["id"])
    method = (payload.method or "").strip().lower()
    if method not in ("mpesa", "bank"):
        raise DomainError(422, "invalid_value", "invalid payment method")
    if not is_uuid(payload.lot_id):
        raise DomainError(422, "invalid_reference", "Lot not found")
    ctx = await repo.get_lot_context(handle, payload.lot_id)
    if ctx is None:
        raise DomainError(422, "invalid_reference", "Lot not found")
    if (
        ctx["lot_status"] in ("withdrawn", "cancelled")
        or ctx["listing_discarded_at"] is not None
        or ctx["listing_status"] == "withdrawn"
    ):
        raise DomainError(409, "invalid_state", "This lot is not open for deposits")
    tier = await _resolve_tier(handle, ctx)
    if tier is None:
        raise DomainError(409, "invalid_state", "No deposit tier is configured for this lot")
    msisdn = None
    if method == "mpesa":
        msisdn = _resolve_msisdn(payload.msisdn_e164, handle.bidder.get("mobile_e164"))
    result = await repo.create_deposit(
        handle,
        bidder_id,
        str(ctx["auction_id"]),
        str(tier["id"]),
        method,
        key,
        msisdn,
    )
    intent_id = result["payment_intent_id"]
    intent = await payments_repo.get_intent(handle, intent_id)
    stk_push = None
    if not result["replayed"] and method == "mpesa":
        stk = await get_mpesa().stk_push(
            msisdn=str(intent["msisdn_e164"]),
            amount=Decimal(str(intent["amount"])),
            reference=intent["reference"],
            description=f"LeakeyBid deposit {intent['reference']}",
        )
        await payments_repo.register_stk_checkout(
            handle, intent_id, stk.get("merchant_request_id"), stk.get("checkout_request_id")
        )
        await payments_repo.update_intent_status(handle, intent_id, "waiting_pin")
        intent = await payments_repo.get_intent(handle, intent_id)
        stk_push = {k: stk.get(k) for k in STK_KEYS}
    deposit = await repo.get_deposit(handle, result["deposit_id"], bidder_id=bidder_id)
    return {
        "replayed": result["replayed"],
        "deposit": await _detail(handle, deposit),
        "payment_intent": intent_view(intent),
        "stk_push": stk_push,
    }


async def retry_mpesa(handle: TxHandle, deposit_id: str, provided_msisdn: str | None, key: str) -> dict:
    bidder_id = str(handle.bidder["id"])
    existing = await _owned_deposit(handle, deposit_id, bidder_id)
    if existing["method"] == "mpesa":
        msisdn = _resolve_msisdn(provided_msisdn, handle.bidder.get("mobile_e164"))
    else:
        msisdn = provided_msisdn
    result = await repo.create_mpesa_intent(handle, bidder_id, deposit_id, key, msisdn)
    intent_id = result["payment_intent_id"]
    intent = await payments_repo.get_intent(handle, intent_id)
    stk_push = None
    if not result["replayed"]:
        stk = await get_mpesa().stk_push(
            msisdn=str(intent["msisdn_e164"]),
            amount=Decimal(str(intent["amount"])),
            reference=intent["reference"],
            description=f"LeakeyBid deposit {intent['reference']}",
        )
        await payments_repo.register_stk_checkout(
            handle, intent_id, stk.get("merchant_request_id"), stk.get("checkout_request_id")
        )
        await payments_repo.update_intent_status(handle, intent_id, "waiting_pin")
        intent = await payments_repo.get_intent(handle, intent_id)
        stk_push = {k: stk.get(k) for k in STK_KEYS}
    return {
        "replayed": result["replayed"],
        "deposit_id": deposit_id,
        "payment_intent": intent_view(intent),
        "stk_push": stk_push,
    }


async def list_my_deposits(handle: TxHandle, page: PageParams, *, status: str | None = None, auction_id: str | None = None) -> dict:
    auction_id = _uuid_filter(auction_id, "auction_id")
    result = await repo.list_deposits(
        handle, page, bidder_id=str(handle.bidder["id"]), status=status or None, auction_id=auction_id
    )
    result["items"] = [_summary_view(r) for r in result["items"]]
    return result


async def get_my_deposit(handle: TxHandle, deposit_id: str) -> dict:
    row = await _owned_deposit(handle, deposit_id, str(handle.bidder["id"]))
    return await _detail(handle, row)


# ---------------------------------------------------------------- admin reads
async def admin_list_deposits(
    handle: TxHandle,
    page: PageParams,
    *,
    status: str | None = None,
    auction_id: str | None = None,
    bidder_id: str | None = None,
    bidder_number: int | None = None,
    q: str | None = None,
) -> dict:
    auction_id = _uuid_filter(auction_id, "auction_id")
    bidder_id = _uuid_filter(bidder_id, "bidder_id")
    result = await repo.list_deposits(
        handle,
        page,
        status=status or None,
        auction_id=auction_id,
        bidder_id=bidder_id,
        bidder_number=bidder_number,
        q=q.strip() if q and q.strip() else None,
    )
    result["items"] = [_summary_view(r) for r in result["items"]]
    return result


async def admin_get_deposit(handle: TxHandle, deposit_id: str) -> dict:
    if not is_uuid(deposit_id):
        raise DomainError(404, "not_found", "Deposit not found")
    row = await repo.get_deposit(handle, deposit_id)
    if row is None:
        raise DomainError(404, "not_found", "Deposit not found")
    return await _detail(handle, row)
