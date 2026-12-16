import hashlib
import json

from app.core.deps import TxHandle, accessible_yard_ids, assert_yard_access, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.approvals import repo as approvals_repo
from app.modules.listings import repo


async def _detail(handle: TxHandle, listing_id: str) -> dict:
    listing = await repo.get_listing(handle, listing_id)
    if listing is None:
        raise DomainError(404, "not_found", "Listing not found")
    await assert_yard_access(handle, str(listing["yard_id"]))
    listing["status_events"] = await repo.list_events(handle, listing_id)
    listing["media"] = await repo.list_media(handle, listing_id)
    listing["damage_points"] = await repo.list_damage_points(handle, listing_id)
    listing["condition_items"] = await repo.list_condition_items(handle, listing_id)
    listing["documents"] = await repo.list_documents(handle, listing_id)
    listing["reserve_changes"] = await repo.list_reserve_changes(handle, listing_id)
    listing["blockers"], listing["permitted_actions"] = await _workflow_state(handle, listing)
    return listing


async def get_listing(handle: TxHandle, listing_id: str) -> dict:
    if not is_uuid(listing_id):
        raise DomainError(404, "not_found", "Listing not found")
    return await _detail(handle, listing_id)


async def list_listings(handle: TxHandle, page: PageParams, status: str | None, q: str | None, consignor_id: str | None, yard_id: str | None, include_discarded: bool) -> dict:
    for value in (consignor_id, yard_id):
        if value and not is_uuid(value):
            raise DomainError(422, "invalid_value", "Invalid filter id")
    allowed = await accessible_yard_ids(handle)
    if yard_id and allowed is not None and yard_id not in allowed:
        return {"items": [], "next_cursor": None}
    return await repo.list_listings(handle, page, status, q, consignor_id, yard_id, include_discarded, allowed)


async def create_listing(handle: TxHandle, payload, key: str) -> dict:
    data = payload.model_dump()
    data["import_row_id"] = None
    request_hash = hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    scope = f"listing:create:{handle.ctx.actor_id}"
    await repo.lock_create_idempotency(handle, scope, key)
    previous = await repo.get_create_idempotency(handle, scope, key)
    if previous is not None:
        if previous["request_hash"] != request_hash:
            raise DomainError(409, "idempotency_conflict", "Idempotency-Key was already used for a different listing")
        return await _detail(handle, str(previous["listing_id"]))
    for field in ("vehicle_id", "consignor_id", "yard_id"):
        if not is_uuid(data[field]):
            raise DomainError(422, "invalid_value", f"{field} must be a UUID")
    await assert_yard_access(handle, data["yard_id"])
    if not await repo.vehicle_exists(handle, data["vehicle_id"]):
        raise DomainError(422, "invalid_reference", "Vehicle does not exist")
    consignor_status = await repo.consignor_status(handle, data["consignor_id"])
    if consignor_status is None:
        raise DomainError(422, "invalid_reference", "Consignor does not exist")
    if consignor_status != "active":
        raise DomainError(422, "invalid_value", "Consignor is not active")
    yard_status = await repo.yard_status(handle, data["yard_id"])
    if yard_status is None:
        raise DomainError(422, "invalid_reference", "Yard does not exist")
    if yard_status != "active":
        raise DomainError(422, "invalid_value", "Yard is not active")
    if data.get("planned_auction_id") and not is_uuid(data["planned_auction_id"]):
        raise DomainError(422, "invalid_value", "planned_auction_id must be a UUID")
    if data.get("deposit_tier_id") and not is_uuid(data["deposit_tier_id"]):
        raise DomainError(422, "invalid_value", "deposit_tier_id must be a UUID")
    listing_id = await repo.insert_listing(handle, data)
    await repo.insert_status_event(handle, listing_id, None, "draft", "staff", handle.ctx.actor_id, "created")
    await repo.put_create_idempotency(handle, scope, key, request_hash, listing_id)
    return await _detail(handle, listing_id)


async def update_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    existing = await get_listing(handle, listing_id)
    if existing["status"] != "draft" or existing["discarded_at"] is not None:
        raise DomainError(409, "invalid_state", "Only a draft listing can be edited")
    data = payload.model_dump()
    data["row_version"] = payload.row_version
    if data.get("yard_id"):
        await assert_yard_access(handle, data["yard_id"])
        yard_status = await repo.yard_status(handle, data["yard_id"])
        if yard_status != "active":
            raise DomainError(422, "invalid_value", "Yard does not exist or is not active")
    for field in ("planned_auction_id", "deposit_tier_id"):
        if data.get(field) and not is_uuid(data[field]):
            raise DomainError(422, "invalid_value", f"{field} must be a UUID")
    row = await repo.update_listing(handle, listing_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    return await _detail(handle, listing_id)


async def _validation_errors(handle: TxHandle, listing: dict) -> list[dict]:
    errors: list[dict] = []
    if listing["valuation_amount"] is None:
        errors.append({"field": "valuation_amount", "message": "Valuation amount is required"})
    if listing["reserve_amount"] is None:
        errors.append({"field": "reserve_amount", "message": "Reserve amount is required"})
    elif listing["reserve_amount"] <= 0:
        errors.append({"field": "reserve_amount", "message": "Reserve amount must be greater than zero"})
    if not listing["sale_reason"]:
        errors.append({"field": "sale_reason", "message": "Sale reason is required"})
    if not listing["runs"]:
        errors.append({"field": "runs", "message": "Running condition is required"})
    if listing["price_guide_min"] is not None and listing["price_guide_max"] is not None and listing["price_guide_max"] < listing["price_guide_min"]:
        errors.append({"field": "price_guide_max", "message": "Price guide maximum must not be below the minimum"})
    if await repo.yard_status(handle, str(listing["yard_id"])) != "active":
        errors.append({"field": "yard_id", "message": "Yard does not exist or is not active"})
    if await repo.consignor_status(handle, str(listing["consignor_id"])) != "active":
        errors.append({"field": "consignor_id", "message": "Consignor does not exist or is not active"})
    if not await repo.vehicle_exists(handle, str(listing["vehicle_id"])):
        errors.append({"field": "vehicle_id", "message": "Vehicle does not exist"})
    return errors


async def submit_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] != "draft" or listing["discarded_at"] is not None:
        raise DomainError(409, "invalid_state", "Only a draft listing can be sent for review")
    errors = await _validation_errors(handle, listing)
    if errors:
        raise DomainError(422, "validation_failed", "The listing has validation errors", {"errors": errors})
    row = await repo.set_submitted(handle, listing_id, handle.ctx.actor_id, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    await repo.insert_status_event(handle, listing_id, "draft", "in_review", "staff", handle.ctx.actor_id, "submitted for review")
    return await _detail(handle, listing_id)


async def review_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] != "in_review" or listing["review_outcome"] is not None:
        raise DomainError(409, "invalid_state", "Listing is not awaiting review")
    if str(listing["created_by"]) == str(handle.ctx.actor_id):
        raise DomainError(409, "reviewer_not_creator", "A listing is reviewed by someone other than its creator")
    handle.ctx.reason = payload.note
    await bind_actor(handle)
    row = await repo.set_review(handle, listing_id, payload.outcome, payload.note, handle.ctx.actor_id, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    to_status = "in_review" if payload.outcome == "approved" else "draft"
    await repo.insert_status_event(handle, listing_id, "in_review", to_status, "staff", handle.ctx.actor_id, f"review {payload.outcome}" + (f": {payload.note}" if payload.note else ""))
    return await _detail(handle, listing_id)


async def publish_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] != "in_review" or listing["review_outcome"] != "approved":
        raise DomainError(409, "invalid_state", "Listing must be reviewed and approved before publishing")
    missing = await repo.missing_required_shots(handle, listing_id)
    approval_id = payload.missing_shots_approval_id
    if missing:
        if not approval_id:
            raise DomainError(422, "missing_shots", "Required photos are missing", {"missing": missing})
        if not is_uuid(approval_id):
            raise DomainError(422, "invalid_value", "missing_shots_approval_id must be a UUID")
        handle.ctx.approval_id = approval_id
        await bind_actor(handle)
        await repo.consume_missing_shots(handle, approval_id, listing_id)
    else:
        approval_id = None
    row = await repo.set_published(handle, listing_id, handle.ctx.actor_id, approval_id, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    await repo.insert_status_event(handle, listing_id, "in_review", "published", "staff", handle.ctx.actor_id, "published")
    return await _detail(handle, listing_id)


async def withdraw_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] not in ("published", "re_auction"):
        raise DomainError(409, "invalid_state", "Only a published listing can be withdrawn")
    if payload.document_id is not None:
        if not is_uuid(payload.document_id) or not await repo.document_exists(handle, payload.document_id):
            raise DomainError(422, "invalid_reference", "Document does not exist")
    handle.ctx.reason = payload.note or payload.reason
    await bind_actor(handle)
    row = await repo.set_withdrawn(handle, listing_id, handle.ctx.actor_id, payload.reason, payload.note, payload.document_id, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    await repo.insert_status_event(handle, listing_id, listing["status"], "withdrawn", "staff", handle.ctx.actor_id, payload.note or payload.reason)
    return await _detail(handle, listing_id)


async def discard_listing(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] != "draft" or listing["discarded_at"] is not None:
        raise DomainError(409, "invalid_state", "Only a draft listing can be discarded")
    row = await repo.set_discarded(handle, listing_id, payload.row_version)
    if row is None:
        raise DomainError(409, "stale_version", "Listing was changed by someone else; reload and retry")
    await repo.insert_status_event(handle, listing_id, "draft", "draft", "staff", handle.ctx.actor_id, "discarded")
    return await _detail(handle, listing_id)


async def _workflow_state(handle: TxHandle, listing: dict) -> tuple[list[dict], list[str]]:
    status = listing["status"]
    blockers: list[dict] = []
    if status == "draft" and listing.get("discarded_at") is None:
        blockers = await _validation_errors(handle, listing)
        actions = ["edit", "discard"]
        if not blockers:
            actions.append("submit")
        return blockers, actions
    if status == "in_review":
        actions = ["review"]
        if listing.get("review_outcome") == "approved":
            actions.append("publish")
        return blockers, actions
    if status == "published":
        return blockers, ["withdraw", "add_to_auction"]
    if status in ("in_auction", "re_auction"):
        return blockers, []
    return blockers, []


async def list_events(handle: TxHandle, listing_id: str) -> list[dict]:
    await get_listing(handle, listing_id)
    return await repo.list_events(handle, listing_id)


async def list_reserve_changes(handle: TxHandle, listing_id: str) -> list[dict]:
    await get_listing(handle, listing_id)
    return await repo.list_reserve_changes(handle, listing_id)


async def create_reserve_change(handle: TxHandle, listing_id: str, payload) -> dict:
    listing = await get_listing(handle, listing_id)
    if listing["status"] in ("withdrawn", "sold", "in_auction"):
        raise DomainError(409, "invalid_state", "Reserve cannot be changed in the listing's current status")
    if not is_uuid(payload.document_id) or not await repo.document_exists(handle, payload.document_id):
        raise DomainError(422, "invalid_reference", "A supporting document is required")
    old_amount = listing["reserve_amount"] if listing["reserve_amount"] is not None else 0
    change = await repo.insert_reserve_change(handle, listing_id, old_amount, payload.new_amount, payload.reason, payload.document_id)
    approval_id = await approvals_repo.insert_request(handle, {
        "type": "reserve_change",
        "subject_type": "reserve_change",
        "subject_id": str(change["id"]),
        "payload_before": None,
        "payload_after": None,
        "reason": payload.reason,
        "evidence_document_id": payload.document_id,
        "requested_by": handle.ctx.actor_id,
    })
    approval = await approvals_repo.get_request(handle, approval_id)
    return {"reserve_change": change, "approval_request": approval}


async def apply_reserve_change(handle: TxHandle, listing_id: str, change_id: str, payload) -> dict:
    await get_listing(handle, listing_id)
    if not is_uuid(change_id) or not is_uuid(payload.approval_id):
        raise DomainError(404, "not_found", "Reserve change not found")
    change = await repo.get_reserve_change(handle, change_id)
    if change is None or str(change["listing_id"]) != listing_id:
        raise DomainError(404, "not_found", "Reserve change not found")
    if change["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Reserve change is already {change['status']}")
    handle.ctx.approval_id = payload.approval_id
    handle.ctx.reason = change["reason"]
    await bind_actor(handle)
    updated = await repo.apply_reserve_change(handle, change_id, payload.approval_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Reserve change is no longer pending")
    return updated


async def reject_reserve_change(handle: TxHandle, listing_id: str, change_id: str, payload) -> dict:
    await get_listing(handle, listing_id)
    if not is_uuid(change_id):
        raise DomainError(404, "not_found", "Reserve change not found")
    change = await repo.get_reserve_change(handle, change_id)
    if change is None or str(change["listing_id"]) != listing_id:
        raise DomainError(404, "not_found", "Reserve change not found")
    if change["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Reserve change is already {change['status']}")
    handle.ctx.reason = payload.reason
    await bind_actor(handle)
    updated = await repo.reject_reserve_change(handle, change_id, payload.reason, payload.row_version)
    if updated is None:
        raise DomainError(409, "stale_version", "Reserve change was changed by someone else; reload and retry")
    return updated
