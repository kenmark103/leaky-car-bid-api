from fastapi import APIRouter, Depends, Response

from app.api_contracts.bidder import (
    ActionResponse,
    WatchlistListResponse,
    WatchlistResponse,
)
from app.core.deps import TxHandle, current_bidder
from app.core.http import ME_ERROR_RESPONSES, wrap
from app.modules.watchlist import schemas, service

router = APIRouter(tags=["watchlist"])


@router.get("/me/watchlist", summary="List my watched listings", response_model=WatchlistListResponse, responses=ME_ERROR_RESPONSES)
async def list_watchlist(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_watchlist(handle), "next_cursor": None})


@router.post("/me/watchlist", summary="Add a listing or lot to my watchlist", status_code=201, response_model=WatchlistResponse, responses=ME_ERROR_RESPONSES)
async def add_watchlist(payload: schemas.WatchlistAdd, response: Response, handle: TxHandle = Depends(current_bidder)):
    item, created = await service.add_watchlist(handle, payload)
    response.status_code = 201 if created else 200
    return wrap(item)


@router.delete("/me/watchlist/{listing_id}", summary="Remove a listing from my watchlist", response_model=ActionResponse, responses=ME_ERROR_RESPONSES)
async def remove_watchlist(listing_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.remove_watchlist(handle, listing_id))
