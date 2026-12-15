from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, require_any_permission, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.auctions import schemas, service
from app.api_contracts.public import AuctionListResponse, AuctionResponse

router = APIRouter(tags=["auctions"])

READERS = ("auctions.manage", "lots.manage", "bidding.control")


@router.get("/public/auctions", summary="List upcoming and live public auctions", response_model=AuctionListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_auctions(
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.public_list_auctions(handle, page, q))


@router.get("/public/auctions/{auction_id}", summary="View a public auction with its lots", response_model=AuctionResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_auction(auction_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_get_auction(handle, auction_id))


@router.get("/admin/auctions", summary="List auctions (admin)")
async def admin_auctions(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_any_permission(*READERS)),
):
    return ok(await service.list_auctions(handle, page, status, q))


@router.post("/admin/auctions", summary="Create a draft auction (auction manager only)", status_code=201)
async def create_auction(payload: schemas.AuctionCreate, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.create_auction(handle, payload), status_code=201)


@router.get("/admin/auctions/{auction_id}", summary="View an auction with yards, lots and changes")
async def admin_auction(auction_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return ok(await service.get_auction(handle, auction_id))


@router.patch("/admin/auctions/{auction_id}", summary="Edit a draft auction")
async def update_auction(auction_id: str, payload: schemas.AuctionUpdate, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.update_auction(handle, auction_id, payload))


@router.post("/admin/auctions/{auction_id}/schedule", summary="Set a draft auction schedule")
async def schedule_auction(auction_id: str, payload: schemas.AuctionSchedule, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.schedule_auction(handle, auction_id, payload))


@router.post("/admin/auctions/{auction_id}/publish", summary="Publish an auction and freeze its settings version")
async def publish_auction(auction_id: str, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.publish_auction(handle, auction_id))


@router.put("/admin/auctions/{auction_id}/yards", summary="Assign the yards for an auction")
async def assign_yards(auction_id: str, payload: schemas.AuctionYardsAssign, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.assign_yards(handle, auction_id, payload))


@router.get("/admin/auctions/{auction_id}/changes", summary="List reschedule/cancel changes for an auction")
async def list_changes(auction_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return ok({"items": await service.list_changes(handle, auction_id), "next_cursor": None})


@router.post("/admin/auctions/{auction_id}/changes", summary="Request a reschedule or cancellation (second-person approval)", status_code=201)
async def create_change(auction_id: str, payload: schemas.AuctionChangeCreate, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.create_change(handle, auction_id, payload), status_code=201)


@router.post("/admin/auctions/{auction_id}/changes/{change_id}/apply", summary="Apply an approved auction change")
async def apply_change(auction_id: str, change_id: str, payload: schemas.AuctionChangeApply, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.apply_change(handle, auction_id, change_id, payload))


@router.post("/admin/auctions/{auction_id}/changes/{change_id}/reject", summary="Reject a pending auction change")
async def reject_change(auction_id: str, change_id: str, payload: schemas.AuctionChangeReject, handle: TxHandle = Depends(require_permission("auctions.manage"))):
    return ok(await service.reject_change(handle, auction_id, change_id, payload))
