from fastapi import APIRouter, Depends, Query

from app.core.deps import (
    TxHandle,
    idempotency_key,
    require_any_permission,
    require_permission,
)
from app.core.http import wrap
from app.core.pagination import PageParams, page_params
from app.modules.listings import schemas, service

router = APIRouter(tags=["listings"])

LIST_READERS = ("listings.create", "listings.review", "listings.publish", "listings.manage")


@router.get("/admin/listings", summary="List listings")
async def list_listings(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    consignor_id: str | None = Query(default=None),
    yard_id: str | None = Query(default=None),
    include_discarded: bool = Query(default=False),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_any_permission(*LIST_READERS)),
):
    return wrap(await service.list_listings(handle, page, status, q, consignor_id, yard_id, include_discarded))


@router.post("/admin/listings", summary="Create a draft listing", status_code=201)
async def create_listing(payload: schemas.ListingCreate, handle: TxHandle = Depends(require_permission("listings.create")), key: str = Depends(idempotency_key)):
    return wrap(await service.create_listing(handle, payload, key))


@router.get("/admin/listings/{listing_id}", summary="View a listing with media, documents, events and reserve changes")
async def get_listing(listing_id: str, handle: TxHandle = Depends(require_any_permission(*LIST_READERS))):
    return wrap(await service.get_listing(handle, listing_id))


@router.patch("/admin/listings/{listing_id}", summary="Edit a draft listing")
async def update_listing(listing_id: str, payload: schemas.ListingUpdate, handle: TxHandle = Depends(require_permission("listings.create"))):
    return wrap(await service.update_listing(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/submit", summary="Send a draft listing for review")
async def submit_listing(listing_id: str, payload: schemas.ListingTransition, handle: TxHandle = Depends(require_permission("listings.create"))):
    return wrap(await service.submit_listing(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/review", summary="Review a submitted listing (not the creator)")
async def review_listing(listing_id: str, payload: schemas.ReviewRequest, handle: TxHandle = Depends(require_permission("listings.review"))):
    return wrap(await service.review_listing(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/publish", summary="Publish an approved listing")
async def publish_listing(listing_id: str, payload: schemas.PublishRequest, handle: TxHandle = Depends(require_permission("listings.publish"))):
    return wrap(await service.publish_listing(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/withdraw", summary="Withdraw a published listing")
async def withdraw_listing(listing_id: str, payload: schemas.WithdrawRequest, handle: TxHandle = Depends(require_permission("listings.manage"))):
    return wrap(await service.withdraw_listing(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/discard", summary="Discard a draft listing")
async def discard_listing(listing_id: str, payload: schemas.ListingTransition, handle: TxHandle = Depends(require_permission("listings.create"))):
    return wrap(await service.discard_listing(handle, listing_id, payload))


@router.get("/admin/listings/{listing_id}/status-events", summary="Listing status history")
async def listing_events(listing_id: str, handle: TxHandle = Depends(require_any_permission(*LIST_READERS))):
    return wrap({"items": await service.list_events(handle, listing_id), "next_cursor": None})


@router.get("/admin/listings/{listing_id}/reserve-changes", summary="List reserve changes")
async def reserve_changes(listing_id: str, handle: TxHandle = Depends(require_any_permission(*LIST_READERS))):
    return wrap({"items": await service.list_reserve_changes(handle, listing_id), "next_cursor": None})


@router.post("/admin/listings/{listing_id}/reserve-changes", summary="Request a reserve change (needs document and second-person approval)", status_code=201)
async def create_reserve_change(listing_id: str, payload: schemas.ReserveChangeCreate, handle: TxHandle = Depends(require_permission("listings.manage"))):
    return wrap(await service.create_reserve_change(handle, listing_id, payload))


@router.post("/admin/listings/{listing_id}/reserve-changes/{change_id}/apply", summary="Apply an approved reserve change")
async def apply_reserve_change(listing_id: str, change_id: str, payload: schemas.ReserveChangeApply, handle: TxHandle = Depends(require_permission("listings.manage"))):
    return wrap(await service.apply_reserve_change(handle, listing_id, change_id, payload))


@router.post("/admin/listings/{listing_id}/reserve-changes/{change_id}/reject", summary="Reject a pending reserve change")
async def reject_reserve_change(listing_id: str, change_id: str, payload: schemas.ReserveChangeReject, handle: TxHandle = Depends(require_permission("listings.manage"))):
    return wrap(await service.reject_reserve_change(handle, listing_id, change_id, payload))
