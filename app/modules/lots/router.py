from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from app.api_contracts.public import LotListResponse, LotResponse
from app.core.deps import TxHandle, app_tx, require_any_permission, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.lots import schemas, service

router = APIRouter(tags=["lots"])

READERS = ("auctions.manage", "lots.manage", "bidding.control")


@router.get("/public/lots", summary="Search public lots with combined filters", response_model=LotListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_lots(
    q: str | None = Query(default=None),
    make_id: int | None = Query(default=None),
    model_id: int | None = Query(default=None),
    year_from: int | None = Query(default=None, ge=1900, le=2100),
    year_to: int | None = Query(default=None, ge=1900, le=2100),
    condition: str | None = Query(default=None, description="starts_drives, starts_not_drives, no_start, not_tested"),
    category: str | None = Query(default=None, description="Vehicle body type/category"),
    price_min: Decimal | None = Query(default=None, ge=0),
    price_max: Decimal | None = Query(default=None, ge=0),
    yard_id: str | None = Query(default=None),
    auction_id: str | None = Query(default=None),
    auction_date_from: date | None = Query(default=None),
    auction_date_to: date | None = Query(default=None),
    sort: str = Query(default="closing_soon", description="closing_soon, newest, price_asc, price_desc"),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.public_search(
        handle,
        page,
        q=q,
        make_id=make_id,
        model_id=model_id,
        year_from=year_from,
        year_to=year_to,
        condition=condition,
        category=category,
        price_min=price_min,
        price_max=price_max,
        yard_id=yard_id,
        auction_id=auction_id,
        auction_date_from=auction_date_from,
        auction_date_to=auction_date_to,
        sort=sort,
    ))


@router.get("/public/lots/{lot_id}", summary="View a public lot with media and condition notes", response_model=LotResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_lot(lot_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_get_lot(handle, lot_id))


@router.get("/admin/auctions/{auction_id}/lots", summary="List the lots of an auction")
async def admin_auction_lots(auction_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return wrap({"items": await service.list_lots(handle, auction_id), "next_cursor": None})


@router.post("/admin/auctions/{auction_id}/lots", summary="Add a published listing to an auction as a lot", status_code=201)
async def create_lot(auction_id: str, payload: schemas.LotCreate, handle: TxHandle = Depends(require_permission("lots.manage"))):
    return wrap(await service.create_lot(handle, auction_id, payload))


@router.post("/admin/auctions/{auction_id}/lots/reorder", summary="Reorder the scheduled lots of an auction")
async def reorder_lots(auction_id: str, payload: schemas.LotReorder, handle: TxHandle = Depends(require_permission("lots.manage"))):
    return wrap({"items": await service.reorder_lots(handle, auction_id, payload), "next_cursor": None})


@router.get("/admin/lots/{lot_id}", summary="View a lot (admin)")
async def admin_lot(lot_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return wrap(await service.get_lot(handle, lot_id))


@router.patch("/admin/lots/{lot_id}", summary="Edit a scheduled lot before the auction starts")
async def update_lot(lot_id: str, payload: schemas.LotUpdate, handle: TxHandle = Depends(require_permission("lots.manage"))):
    return wrap(await service.update_lot(handle, lot_id, payload))


@router.post("/admin/lots/{lot_id}/withdraw", summary="Withdraw a lot with a reason")
async def withdraw_lot(lot_id: str, payload: schemas.LotWithdraw, handle: TxHandle = Depends(require_permission("lots.manage"))):
    return wrap(await service.withdraw_lot(handle, lot_id, payload))
