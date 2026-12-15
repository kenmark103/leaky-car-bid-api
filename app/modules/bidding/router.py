from fastapi import APIRouter, Depends

from app.core.deps import TxHandle, current_bidder, idempotency_key
from app.core.http import ME_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.bidding import schemas, service
from app.api_contracts.bidder import BidListResponse, BidResponse, EligibilityResponse

router = APIRouter(tags=["bidding"])


@router.post("/me/lots/{lot_id}/bids", summary="Place a bid on a live lot", response_model=BidResponse, responses=ME_ERROR_RESPONSES)
async def place_bid(
    lot_id: str,
    payload: schemas.BidCreate,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    return wrap(await service.place_bid(handle, lot_id, str(handle.bidder["id"]), payload, key))


@router.get("/me/lots/{lot_id}/eligibility", summary="Can I bid on this lot, and if not, why", response_model=EligibilityResponse, responses=ME_ERROR_RESPONSES)
async def lot_eligibility(lot_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.eligibility(handle, lot_id, str(handle.bidder["id"])))


@router.get("/me/bids", summary="List my bids with leading/outbid/won/lost status", response_model=BidListResponse, responses=ME_ERROR_RESPONSES)
async def my_bids(
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.my_bids(handle, str(handle.bidder["id"]), page))
