from fastapi import APIRouter, Depends

from app.core.deps import TxHandle, current_bidder
from app.core.http import ok
from app.modules.watchlist import schemas, service

router = APIRouter(tags=["watchlist"])


@router.get("/me/watchlist", summary="List my watched listings")
async def list_watchlist(handle: TxHandle = Depends(current_bidder)):
    return ok({"items": await service.list_watchlist(handle), "next_cursor": None})


@router.post("/me/watchlist", summary="Add a listing or lot to my watchlist", status_code=201)
async def add_watchlist(payload: schemas.WatchlistAdd, handle: TxHandle = Depends(current_bidder)):
    item, created = await service.add_watchlist(handle, payload)
    return ok(item, status_code=201 if created else 200)


@router.delete("/me/watchlist/{listing_id}", summary="Remove a listing from my watchlist")
async def remove_watchlist(listing_id: str, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.remove_watchlist(handle, listing_id))
