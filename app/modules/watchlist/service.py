from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.modules.watchlist import repo


async def list_watchlist(handle: TxHandle) -> list[dict]:
    return await repo.list_watchlist(handle, handle.bidder["id"])


async def add_watchlist(handle: TxHandle, payload) -> tuple[dict, bool]:
    listing_id = payload.listing_id
    if payload.lot_id is not None:
        if not is_uuid(payload.lot_id):
            raise DomainError(404, "not_found", "Lot not found")
        lot = await repo.lot_listing(handle, payload.lot_id)
        if lot is None:
            raise DomainError(404, "not_found", "Lot not found")
        if lot["status"] in ("withdrawn", "cancelled"):
            raise DomainError(404, "not_found", "Lot not found")
        if listing_id is not None and str(lot["listing_id"]) != str(listing_id):
            raise DomainError(422, "invalid_reference", "lot_id does not belong to the given listing_id")
        listing_id = str(lot["listing_id"])
    if listing_id is None:
        raise DomainError(422, "validation_failed", "Provide a listing_id or lot_id",
                          {"errors": [{"field": "listing_id", "message": "listing_id or lot_id is required"}]})
    if not is_uuid(listing_id):
        raise DomainError(404, "not_found", "Listing not found")
    listing = await repo.listing_for_watch(handle, listing_id)
    if listing is None:
        raise DomainError(404, "not_found", "Listing not found")
    if listing["discarded_at"] is not None or listing["status"] not in ("published", "in_auction"):
        raise DomainError(409, "invalid_state", "Only published listings can be added to a watchlist")
    created = await repo.insert_item(handle, handle.bidder["id"], listing_id, payload.source)
    return await repo.get_item(handle, handle.bidder["id"], listing_id), created


async def remove_watchlist(handle: TxHandle, listing_id: str) -> dict:
    if not is_uuid(listing_id):
        raise DomainError(404, "not_found", "Listing is not in your watchlist")
    removed = await repo.delete_item(handle, handle.bidder["id"], listing_id)
    if not removed:
        raise DomainError(404, "not_found", "Listing is not in your watchlist")
    return {"removed": True, "listing_id": listing_id}
