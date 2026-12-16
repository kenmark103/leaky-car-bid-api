from decimal import Decimal, InvalidOperation

from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.bidding import repo

REASON_MESSAGES = {
    "price_changed": "The price changed. Refresh and bid again.",
    "below_increment": "Your bid is below the next allowed increment.",
    "already_leading": "You are already the leading bidder on this lot.",
    "lot_closed": "This lot is closed.",
    "auction_not_live": "Bidding is not live for this auction.",
    "auction_paused": "This auction is paused.",
    "lot_withdrawn": "This lot has been withdrawn.",
    "bidding_not_open": "Bidding has not opened yet.",
    "lot_not_open": "This lot is not open for bidding yet.",
    "not_eligible": "You are not eligible to bid on this lot.",
    "deposit_missing": "A cleared deposit is required before you can bid.",
    "deposit_full": "Your deposit is already securing the maximum number of lots.",
    "deposit_insufficient": "Your deposit does not have enough left for this lot.",
    "phone_not_verified": "Verify your mobile number before bidding.",
    "suspended": "Your bidder account is suspended.",
    "terms_not_accepted": "Accept the current terms before bidding.",
    "onsite_auction": "This is an onsite auction; online bidding is disabled.",
}


def _decimal_amount(value) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise DomainError(422, "invalid_value", "amount must be a number")
    if not amount.is_finite() or amount <= 0:
        raise DomainError(422, "invalid_value", "amount must be greater than zero")
    if amount != amount.quantize(Decimal("0.01")):
        raise DomainError(422, "invalid_value", "amount must have at most 2 decimal places")
    return amount


def _context_view(ctx: dict) -> dict:
    high = ctx.get("high_amount")
    increment = ctx.get("increment")
    next_min = ctx["opening_bid"] if high is None else Decimal(str(high)) + Decimal(str(increment or 0))
    return {
        "lot_id": str(ctx["lot_id"]),
        "auction_id": str(ctx["auction_id"]),
        "auction_name": ctx["auction_name"],
        "auction_mode": ctx.get("auction_mode"),
        "auction_status": ctx["auction_status"],
        "bidding_opens_at": ctx["bidding_opens_at"],
        "lot_number": ctx["lot_number"],
        "lot_status": ctx["lot_status"],
        "opening_bid": ctx["opening_bid"],
        "high_amount": high,
        "high_bidder_id": str(ctx["high_bidder_id"]) if ctx.get("high_bidder_id") else None,
        "bid_count": ctx["bid_count"],
        "current_close_at": ctx["current_close_at"],
        "server_time": ctx["server_time"],
        "increment": increment,
        "minimum_next_bid": next_min,
        "anti_snipe_window_s": ctx["anti_snipe_window_s"],
        "anti_snipe_extension_s": ctx["anti_snipe_extension_s"],
    }


def _eligibility_reason(ctx: dict, bidder_id: str) -> tuple[bool, str | None]:
    if ctx.get("auction_mode", "onsite") != "online":
        return False, "onsite_auction"
    if ctx["auction_status"] == "paused":
        return False, "auction_paused"
    if ctx["auction_status"] != "live":
        if ctx["auction_status"] == "published" and ctx["server_time"] < ctx["bidding_opens_at"]:
            return False, "bidding_not_open"
        return False, "auction_not_live"
    if ctx["lot_status"] == "withdrawn":
        return False, "lot_withdrawn"
    if ctx["lot_status"] == "cancelled":
        return False, "lot_closed"
    if ctx["lot_status"] == "scheduled":
        return False, "lot_not_open"
    if ctx["lot_status"] == "paused":
        return False, "auction_paused"
    if ctx["lot_status"] != "open" or ctx["server_time"] >= ctx["current_close_at"]:
        return False, "lot_closed"
    if ctx["bidder_status"] == "suspended":
        return False, "suspended"
    if ctx["bidder_status"] != "active":
        return False, "suspended"
    if ctx.get("mobile_verified_at") is None:
        return False, "phone_not_verified"
    if ctx.get("terms_missing"):
        return False, "terms_not_accepted"
    if not ctx.get("has_deposit"):
        return False, "deposit_missing"
    if ctx.get("high_bidder_id") and str(ctx["high_bidder_id"]) == bidder_id:
        return False, "already_leading"
    return True, None


async def eligibility(handle: TxHandle, lot_id: str, bidder_id: str) -> dict:
    if not is_uuid(lot_id):
        raise DomainError(404, "not_found", "Lot not found")
    ctx = await repo.get_context(handle, lot_id, bidder_id)
    if ctx is None:
        raise DomainError(404, "not_found", "Lot not found")
    can_bid, reason = _eligibility_reason(ctx, bidder_id)
    body = _context_view(ctx)
    body.update(
        {
            "can_bid": can_bid,
            "reason": reason,
            "message": REASON_MESSAGES.get(reason) if reason else None,
            "has_cleared_deposit": bool(ctx.get("has_deposit")),
            "terms_accepted": not bool(ctx.get("terms_missing")),
        }
    )
    return body


async def place_bid(handle: TxHandle, lot_id: str, bidder_id: str, payload, key: str) -> dict:
    if not is_uuid(lot_id):
        raise DomainError(404, "not_found", "Lot not found")
    if payload.device_id is not None and not is_uuid(payload.device_id):
        raise DomainError(422, "invalid_value", "device_id must be a UUID")
    amount = _decimal_amount(payload.amount)
    ctx = await repo.get_context(handle, lot_id, bidder_id)
    if ctx is None:
        raise DomainError(404, "not_found", "Lot not found")

    result = await repo.place_bid(
        handle,
        lot_id=lot_id,
        bidder_id=bidder_id,
        amount=amount,
        key=key,
        client_sent_at=payload.client_sent_at,
        ip=handle.ctx.ip,
        user_agent=handle.ctx.user_agent,
        device_id=payload.device_id,
        fast_bid=payload.fast_bid,
    )

    db_reason = result.get("reason")
    reason = db_reason
    if db_reason == "not_eligible" and not ctx.get("has_deposit"):
        reason = "deposit_missing"
    elif db_reason == "lot_closed" and ctx.get("lot_status") == "withdrawn":
        reason = "lot_withdrawn"
    elif db_reason == "auction_not_live" and ctx.get("auction_status") == "paused":
        reason = "auction_paused"

    bid = await repo.get_bid(handle, int(result["bid_id"]))
    accepted = bool(result["accepted"])
    return {
        "accepted": accepted,
        "bid_id": int(result["bid_id"]),
        "seq_no": bid.get("seq_no") if bid else None,
        "amount": amount,
        "status": "accepted" if accepted else "rejected",
        "reason": db_reason,
        "reason_code": reason,
        "message": None if accepted else REASON_MESSAGES.get(reason, "Your bid was not accepted."),
        "high_amount": result.get("high_amount"),
        "close_at": result.get("close_at"),
        "minimum_next_bid": _context_view(ctx)["minimum_next_bid"],
        "lot": {
            "id": str(ctx["lot_id"]),
            "auction_id": str(ctx["auction_id"]),
            "lot_number": ctx["lot_number"],
            "status": ctx["lot_status"],
        },
        "server_time": ctx["server_time"],
    }


def _outcome(row: dict, bidder_id: str) -> str:
    status = row["lot_status"]
    leading = row.get("high_bidder_id") is not None and str(row["high_bidder_id"]) == bidder_id
    if status in ("scheduled", "open", "paused"):
        return "leading" if leading else "outbid"
    if status == "closed":
        if row.get("sale_id") is not None:
            return "won"
        if leading and row.get("lot_result") == "sold":
            return "won"
        if leading and row.get("reserve_decision") == "pending":
            return "reserve_pending"
        return "lost"
    return "void"


def _my_bid_view(row: dict, bidder_id: str) -> dict:
    leading = row.get("high_bidder_id") is not None and str(row["high_bidder_id"]) == bidder_id
    return {
        "lot_id": str(row["lot_id"]),
        "auction_id": str(row["auction_id"]),
        "auction_name": row["auction_name"],
        "auction_status": row["auction_status"],
        "lot_number": row["lot_number"],
        "lot_status": row["lot_status"],
        "lot_result": row["lot_result"],
        "opening_bid": row["opening_bid"],
        "current_close_at": row["current_close_at"],
        "closed_at": row["closed_at"],
        "high_amount": row["high_amount"],
        "high_bidder_number": row["high_bidder_number"],
        "my_amount": row["my_amount"],
        "my_seq_no": row["my_seq_no"],
        "my_bid_id": row["my_bid_id"],
        "my_bid_attempts": row["my_bid_attempts"],
        "last_bid_at": row["last_bid_at"],
        "sale_id": str(row["sale_id"]) if row.get("sale_id") else None,
        "sale_status": row["sale_status"],
        "reserve_decision": row["reserve_decision"],
        "outcome": _outcome(row, bidder_id),
        "is_high_bidder": leading,
    }


async def my_bids(handle: TxHandle, bidder_id: str, page: PageParams) -> dict:
    result = await repo.list_my_bids(handle, bidder_id, page)
    result["items"] = [_my_bid_view(row, bidder_id) for row in result["items"]]
    return result


async def my_bids_snapshot(handle: TxHandle, bidder_id: str) -> list[dict]:
    rows = await repo.my_bids_for_stream(handle, bidder_id)
    return [_my_bid_view(row, bidder_id) for row in rows]
