from typing import Literal

from fastapi import APIRouter, Depends

from app.core.deps import TxHandle, current_bidder, idempotency_key
from app.core.http import ME_ERROR_RESPONSES, error_response, wrap
from app.core.pagination import PageParams, page_params
from app.modules.bidding import schemas, service
from app.api_contracts.bidder import BidListResponse, BidResponse, EligibilityResponse

router = APIRouter(tags=["bidding"])

BidRejectReason = Literal[
    "auction_not_live",
    "auction_paused",
    "lot_closed",
    "lot_withdrawn",
    "already_leading",
    "price_changed",
    "suspended",
    "not_eligible",
    "deposit_missing",
    "phone_not_verified",
    "terms_not_accepted",
    "deposit_full",
    "deposit_insufficient",
    "below_increment",
]

BID_REJECTION_ERRORS: dict[BidRejectReason, tuple[int, str]] = {
    "auction_not_live": (409, "Bidding is not live for this auction."),
    "auction_paused": (409, "This auction is paused."),
    "lot_closed": (409, "This lot is closed."),
    "lot_withdrawn": (409, "This lot has been withdrawn."),
    "already_leading": (409, "You are already the leading bidder on this lot."),
    "price_changed": (409, "The price changed. Refresh and bid again."),
    "suspended": (403, "Your bidder account is suspended."),
    "not_eligible": (403, "You are not eligible to bid on this lot."),
    "deposit_missing": (403, "A cleared deposit is required before bidding."),
    "phone_not_verified": (403, "Verify your mobile number before bidding."),
    "terms_not_accepted": (403, "Accept the current terms before bidding."),
    "deposit_full": (403, "Your deposit is already securing the maximum number of lots."),
    "deposit_insufficient": (403, "Your deposit does not have enough left for this lot."),
    "below_increment": (422, "Your bid is below the next allowed increment."),
}

BID_ERROR_RESPONSES = {
    **ME_ERROR_RESPONSES,
    403: {
        **ME_ERROR_RESPONSES[403],
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}, "examples": {
            "not_eligible": {"value": {"error": {"code": "not_eligible", "message": "You are not eligible to bid on this lot.", "details": {"bid_id": 1, "high_amount": None, "close_at": None}, "request_id": "..."}}}
        }}},
    },
    409: {
        **ME_ERROR_RESPONSES[409],
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}, "examples": {
            "lot_closed": {"value": {"error": {"code": "lot_closed", "message": "This lot is closed.", "details": {"bid_id": 1, "high_amount": "100000.00", "close_at": "2026-01-01T12:00:00Z"}, "request_id": "..."}}}
        }}},
    },
    422: {
        **ME_ERROR_RESPONSES[422],
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}, "examples": {
            "below_increment": {"value": {"error": {"code": "below_increment", "message": "Your bid is below the next allowed increment.", "details": {"bid_id": 1, "high_amount": "100000.00", "close_at": "2026-01-01T12:00:00Z", "min_next_bid": "105000.00"}, "request_id": "..."}}}
        }}},
    },
}


def _rejection_response(body: dict):
    reason = body["reason_code"]
    status_code, message = BID_REJECTION_ERRORS[reason]
    details = {
        "bid_id": body["bid_id"],
        "high_amount": format(body["high_amount"], "f") if body.get("high_amount") is not None else None,
        "close_at": body.get("close_at"),
    }
    if reason in {"below_increment", "price_changed"}:
        minimum = body.get("minimum_next_bid")
        details["min_next_bid"] = format(minimum, "f") if minimum is not None else None
    return error_response(status_code, reason, message, details)


@router.post("/me/lots/{lot_id}/bids", summary="Place a bid on a live lot", response_model=BidResponse, responses=BID_ERROR_RESPONSES)
async def place_bid(
    lot_id: str,
    payload: schemas.BidCreate,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    body = await service.place_bid(handle, lot_id, str(handle.bidder["id"]), payload, key)
    if not body["accepted"]:
        return _rejection_response(body)
    return wrap(body)


@router.get("/me/lots/{lot_id}/eligibility", summary="Can I bid on this lot, and if not, why", response_model=EligibilityResponse, responses=ME_ERROR_RESPONSES)
async def lot_eligibility(lot_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.eligibility(handle, lot_id, str(handle.bidder["id"])))


@router.get("/me/bids", summary="List my bids with leading/outbid/won/lost status", response_model=BidListResponse, responses=ME_ERROR_RESPONSES)
async def my_bids(
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.my_bids(handle, str(handle.bidder["id"]), page))
