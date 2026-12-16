from datetime import timedelta
from decimal import Decimal

from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.integrations.storage import get_storage
from app.modules.auctions import repo as auctions_repo
from app.modules.lots import repo

RUN_VALUES = {"starts_drives", "starts_not_drives", "no_start", "not_tested"}
SORTS = {"closing_soon", "newest", "price_asc", "price_desc"}


def _require_uuid(value: str | None, message: str) -> str:
    if not is_uuid(value):
        raise DomainError(404, "not_found", message)
    return value


async def list_lots(handle: TxHandle, auction_id: str) -> list[dict]:
    _require_uuid(auction_id, "Auction not found")
    auction = await auctions_repo.get_auction(handle, auction_id)
    if auction is None:
        raise DomainError(404, "not_found", "Auction not found")
    return await repo.list_admin_lots(handle, auction_id)


async def get_lot(handle: TxHandle, lot_id: str) -> dict:
    _require_uuid(lot_id, "Lot not found")
    lot = await repo.get_lot(handle, lot_id)
    if lot is None:
        raise DomainError(404, "not_found", "Lot not found")
    return lot


async def create_lot(handle: TxHandle, auction_id: str, payload) -> dict:
    _require_uuid(auction_id, "Auction not found")
    auction = await auctions_repo.get_auction(handle, auction_id)
    if auction is None:
        raise DomainError(404, "not_found", "Auction not found")
    if auction["status"] not in ("draft", "published"):
        raise DomainError(409, "invalid_state", "Lots can only be added before the auction starts")
    if not is_uuid(payload.listing_id):
        raise DomainError(422, "invalid_reference", "Listing does not exist")
    listing = await repo.get_listing_brief(handle, payload.listing_id)
    if listing is None:
        raise DomainError(422, "invalid_reference", "Listing does not exist")
    if listing["discarded_at"] is not None or listing["status"] != "published":
        raise DomainError(409, "invalid_state", "A listing must be published before it can be added to an auction")
    if listing["planned_auction_id"] is not None and str(listing["planned_auction_id"]) != auction_id:
        raise DomainError(409, "invalid_state", "Listing is planned for a different auction")
    if await repo.active_lot_for_listing(handle, payload.listing_id) is not None:
        raise DomainError(409, "invalid_state", "Listing already has an active lot")
    lot_number = payload.lot_number.strip()
    if not lot_number:
        raise DomainError(422, "validation_failed", "Lot number is required", {"errors": [{"field": "lot_number", "message": "Lot number is required"}]})
    if await repo.lot_number_exists(handle, auction_id, lot_number):
        raise DomainError(409, "already_exists", "Lot number is already used in this auction")
    sequence = payload.sequence if payload.sequence is not None else await repo.max_sequence(handle, auction_id) + 1
    if await repo.sequence_exists(handle, auction_id, sequence):
        raise DomainError(409, "already_exists", "Sequence is already used in this auction")
    close_at = payload.scheduled_close_at
    if close_at is None:
        close_at = auction["first_lot_closes_at"] + timedelta(seconds=(sequence - 1) * auction["lot_gap_seconds"])
    lot_id = await repo.insert_lot(handle, {
        "auction_id": auction_id,
        "listing_id": payload.listing_id,
        "lot_number": lot_number,
        "sequence": sequence,
        "opening_bid": payload.opening_bid,
        "scheduled_close_at": close_at,
    })
    if await repo.set_listing_in_auction(handle, payload.listing_id):
        await repo.insert_listing_event(
            handle, payload.listing_id, "published", "in_auction", "staff", handle.ctx.actor_id, "added to auction"
        )
    return await get_lot(handle, lot_id)


async def update_lot(handle: TxHandle, lot_id: str, payload) -> dict:
    existing = await get_lot(handle, lot_id)
    fields = payload.model_fields_set
    if "scheduled_close_at" in fields and payload.scheduled_close_at is None:
        raise DomainError(422, "validation_failed", "Scheduled close time is required", {"errors": [{"field": "scheduled_close_at", "message": "Scheduled close time is required"}]})
    lot_number = payload.lot_number.strip() if "lot_number" in fields and payload.lot_number is not None else existing["lot_number"]
    if not lot_number:
        raise DomainError(422, "validation_failed", "Lot number is required", {"errors": [{"field": "lot_number", "message": "Lot number is required"}]})
    sequence = payload.sequence if "sequence" in fields and payload.sequence is not None else existing["sequence"]
    opening_bid = payload.opening_bid if "opening_bid" in fields and payload.opening_bid is not None else existing["opening_bid"]
    scheduled_close_at = payload.scheduled_close_at if "scheduled_close_at" in fields and payload.scheduled_close_at is not None else existing["scheduled_close_at"]
    auction_id = str(existing["auction_id"])
    if await repo.lot_number_exists(handle, auction_id, lot_number, exclude_id=lot_id):
        raise DomainError(409, "already_exists", "Lot number is already used in this auction")
    if await repo.sequence_exists(handle, auction_id, sequence, exclude_id=lot_id):
        raise DomainError(409, "already_exists", "Sequence is already used in this auction")
    await repo.update_lot(handle, lot_id, {
        "lot_number": lot_number,
        "sequence": sequence,
        "opening_bid": opening_bid,
        "scheduled_close_at": scheduled_close_at,
        "row_version": payload.row_version,
    })
    return await get_lot(handle, lot_id)


async def reorder_lots(handle: TxHandle, auction_id: str, payload) -> list[dict]:
    _require_uuid(auction_id, "Auction not found")
    auction = await auctions_repo.get_auction(handle, auction_id)
    if auction is None:
        raise DomainError(404, "not_found", "Auction not found")
    if not payload.lot_ids or any(not is_uuid(lid) for lid in payload.lot_ids):
        raise DomainError(422, "invalid_value", "lot_ids must be a list of lot UUIDs")
    await repo.reorder_lots(handle, auction_id, payload.lot_ids)
    return await repo.list_admin_lots(handle, auction_id)


async def withdraw_lot(handle: TxHandle, lot_id: str, payload) -> dict:
    existing = await get_lot(handle, lot_id)
    reason = payload.reason.strip()
    if not reason:
        raise DomainError(422, "validation_failed", "A reason is required to withdraw a lot", {"errors": [{"field": "reason", "message": "Reason is required"}]})
    listing_id = str(existing["listing_id"])
    before = await repo.get_listing_status(handle, listing_id)
    await repo.withdraw_lot(handle, lot_id, reason)
    after = await repo.get_listing_status(handle, listing_id)
    if before == "in_auction" and after == "published":
        await repo.insert_listing_event(
            handle, listing_id, "in_auction", "published", "staff", handle.ctx.actor_id, f"lot withdrawn: {reason}"
        )
    return await get_lot(handle, lot_id)


async def public_search(
    handle: TxHandle,
    page: PageParams,
    *,
    q: str | None,
    make_id: int | None,
    model_id: int | None,
    year_from: int | None,
    year_to: int | None,
    condition: str | None,
    category: str | None,
    price_min: Decimal | None,
    price_max: Decimal | None,
    yard_id: str | None,
    auction_id: str | None,
    auction_date_from,
    auction_date_to,
    sort: str,
) -> dict:
    if yard_id and not is_uuid(yard_id):
        raise DomainError(422, "invalid_value", "yard_id must be a UUID")
    if auction_id and not is_uuid(auction_id):
        raise DomainError(422, "invalid_value", "auction_id must be a UUID")
    if auction_date_from is not None and auction_date_to is not None and auction_date_from > auction_date_to:
        raise DomainError(422, "validation_failed", "auction_date_from must not be greater than auction_date_to",
                          {"errors": [{"field": "auction_date_from", "message": "auction_date_from must not be greater than auction_date_to"}]})
    if condition and condition not in RUN_VALUES:
        raise DomainError(422, "invalid_value", "condition must be one of: " + ", ".join(sorted(RUN_VALUES)))
    if sort not in SORTS:
        raise DomainError(422, "invalid_value", "sort must be one of: " + ", ".join(sorted(SORTS)))
    if price_min is not None and price_max is not None and price_min > price_max:
        raise DomainError(422, "validation_failed", "price_min must not be greater than price_max",
                          {"errors": [{"field": "price_min", "message": "price_min must not be greater than price_max"}]})
    if year_from is not None and year_to is not None and year_from > year_to:
        raise DomainError(422, "validation_failed", "year_from must not be greater than year_to",
                          {"errors": [{"field": "year_from", "message": "year_from must not be greater than year_to"}]})
    return await repo.public_search(
        handle,
        page,
        q=q.strip() if q and q.strip() else None,
        make_id=make_id,
        model_id=model_id,
        year_from=year_from,
        year_to=year_to,
        condition=condition,
        category=category.strip() if category and category.strip() else None,
        price_min=price_min,
        price_max=price_max,
        yard_id=yard_id,
        auction_id=auction_id,
        auction_date_from=auction_date_from,
        auction_date_to=auction_date_to,
        sort=sort,
    )


async def public_get_lot(handle: TxHandle, lot_id: str) -> dict:
    if not is_uuid(lot_id):
        raise DomainError(404, "not_found", "Lot not found")
    lot = await repo.public_get_lot(handle, lot_id)
    if lot is None:
        raise DomainError(404, "not_found", "Lot not found")
    listing_id = str(lot["listing_id"])
    lot["media"] = await repo.public_lot_media(handle, listing_id)
    for item in lot["media"]:
        item["url"] = get_storage().signed_url(item.pop("storage_key"))
    lot["public_documents"] = await repo.public_lot_documents(handle, listing_id)
    for item in lot["public_documents"]:
        item["url"] = get_storage().signed_url(item.pop("storage_key"))
    lot["condition_items"] = await repo.public_lot_conditions(handle, listing_id)
    lot["damage_points"] = await repo.public_lot_damage(handle, listing_id)
    return lot
