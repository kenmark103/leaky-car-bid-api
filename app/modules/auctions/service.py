from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.approvals import repo as approvals_repo
from app.modules.auctions import repo
from app.modules.lots import repo as lots_repo


def _schedule_errors(data: dict) -> list[dict]:
    errors: list[dict] = []
    opens = data.get("bidding_opens_at")
    closes = data.get("first_lot_closes_at")
    if opens is not None and closes is not None and opens >= closes:
        errors.append({"field": "first_lot_closes_at", "message": "First lot closing time must be after bidding opens"})
    vf = data.get("viewing_from")
    vt = data.get("viewing_to")
    if vf is not None and vt is not None and vf > vt:
        errors.append({"field": "viewing_to", "message": "Viewing end date must not be before viewing start date"})
    return errors


async def _detail(handle: TxHandle, auction_id: str) -> dict:
    auction = await repo.get_auction(handle, auction_id)
    if auction is None:
        raise DomainError(404, "not_found", "Auction not found")
    auction["yards"] = await repo.list_yards(handle, auction_id)
    auction["lots"] = await lots_repo.list_admin_lots(handle, auction_id)
    auction["changes"] = await repo.list_changes(handle, auction_id)
    return auction


async def get_auction(handle: TxHandle, auction_id: str) -> dict:
    if not is_uuid(auction_id):
        raise DomainError(404, "not_found", "Auction not found")
    return await _detail(handle, auction_id)


async def list_auctions(handle: TxHandle, page: PageParams, status: str | None, q: str | None) -> dict:
    return await repo.list_auctions(handle, page, status, q)


async def create_auction(handle: TxHandle, payload) -> dict:
    data = payload.model_dump()
    errors = _schedule_errors(data)
    if errors:
        raise DomainError(422, "validation_failed", "The auction schedule has validation errors", {"errors": errors})
    settings_id = await repo.get_in_force_settings_id(handle)
    if settings_id is None:
        raise DomainError(409, "invalid_state", "No settings version is in force")
    data["settings_version_id"] = settings_id
    auction_id = await repo.insert_auction(handle, data)
    return await _detail(handle, auction_id)


async def update_auction(handle: TxHandle, auction_id: str, payload) -> dict:
    existing = await get_auction(handle, auction_id)
    if existing["status"] != "draft":
        raise DomainError(409, "invalid_state", "Only a draft auction can be edited; use auction changes for published auctions")
    if existing["row_version"] != payload.row_version:
        raise DomainError(409, "stale_version", "Auction was changed by someone else; reload and retry")
    data = payload.model_dump(exclude_unset=True, exclude={"row_version"})
    if data.get("name") is not None:
        data["name"] = data["name"].strip()
    merged = {**existing, **data}
    errors = _schedule_errors(merged)
    if errors:
        raise DomainError(422, "validation_failed", "The auction schedule has validation errors", {"errors": errors})
    ok = await repo.update_auction_draft(handle, auction_id, data, payload.row_version)
    if not ok:
        raise DomainError(409, "stale_version", "Auction was changed by someone else; reload and retry")
    if any(k in data for k in ("first_lot_closes_at", "lot_gap_seconds")):
        await repo.reschedule_lots(handle, auction_id)
    return await _detail(handle, auction_id)


async def schedule_auction(handle: TxHandle, auction_id: str, payload) -> dict:
    existing = await get_auction(handle, auction_id)
    if existing["status"] != "draft":
        raise DomainError(409, "invalid_state", "Only a draft auction schedule can be edited directly; published auctions use auction changes")
    if existing["row_version"] != payload.row_version:
        raise DomainError(409, "stale_version", "Auction was changed by someone else; reload and retry")
    data = payload.model_dump(exclude={"row_version"})
    errors = _schedule_errors(data)
    if errors:
        raise DomainError(422, "validation_failed", "The auction schedule has validation errors", {"errors": errors})
    ok = await repo.update_auction_draft(handle, auction_id, data, payload.row_version)
    if not ok:
        raise DomainError(409, "stale_version", "Auction was changed by someone else; reload and retry")
    await repo.reschedule_lots(handle, auction_id)
    return await _detail(handle, auction_id)


async def publish_auction(handle: TxHandle, auction_id: str) -> dict:
    existing = await get_auction(handle, auction_id)
    if existing["status"] != "draft":
        raise DomainError(409, "invalid_state", "Only a draft auction can be published")
    if not any(lot["status"] == "scheduled" for lot in existing["lots"]):
        raise DomainError(409, "invalid_state", "An auction needs at least one scheduled lot before publishing")
    await repo.publish_auction(handle, auction_id)
    return await _detail(handle, auction_id)


async def assign_yards(handle: TxHandle, auction_id: str, payload) -> dict:
    existing = await get_auction(handle, auction_id)
    if existing["status"] in ("closed", "cancelled"):
        raise DomainError(409, "invalid_state", "Yards cannot be changed for a closed or cancelled auction")
    cleaned: list[str] = []
    for yard_id in payload.yard_ids:
        if not is_uuid(yard_id):
            raise DomainError(422, "invalid_value", "yard_ids must be UUIDs")
        if yard_id in cleaned:
            continue
        if not await repo.yard_exists(handle, yard_id):
            raise DomainError(422, "invalid_reference", "Yard does not exist")
        cleaned.append(yard_id)
    await repo.replace_yards(handle, auction_id, cleaned)
    return await _detail(handle, auction_id)


async def list_changes(handle: TxHandle, auction_id: str) -> list[dict]:
    await get_auction(handle, auction_id)
    return await repo.list_changes(handle, auction_id)


async def create_change(handle: TxHandle, auction_id: str, payload) -> dict:
    existing = await get_auction(handle, auction_id)
    if existing["status"] in ("closed", "cancelled"):
        raise DomainError(409, "invalid_state", "Auction changes cannot be requested for a closed or cancelled auction")
    if payload.kind == "reschedule":
        if existing["status"] not in ("draft", "published"):
            raise DomainError(409, "invalid_state", "A live or paused auction cannot be rescheduled")
        if all(v is None for v in (payload.new_auction_date, payload.new_bidding_opens_at, payload.new_viewing_from, payload.new_viewing_to)):
            raise DomainError(422, "validation_failed", "A reschedule needs at least one new date or time", {"errors": [{"field": "new_auction_date", "message": "Provide a new date, opening time or viewing dates"}]})
        merged = {
            "bidding_opens_at": payload.new_bidding_opens_at if payload.new_bidding_opens_at is not None else existing["bidding_opens_at"],
            "first_lot_closes_at": existing["first_lot_closes_at"],
            "viewing_from": payload.new_viewing_from if payload.new_viewing_from is not None else existing["viewing_from"],
            "viewing_to": payload.new_viewing_to if payload.new_viewing_to is not None else existing["viewing_to"],
        }
        errors = _schedule_errors(merged)
        if errors:
            raise DomainError(422, "validation_failed", "The new schedule has validation errors", {"errors": errors})
    data = {
        "auction_id": auction_id,
        "kind": payload.kind,
        "old_auction_date": existing["auction_date"],
        "new_auction_date": payload.new_auction_date,
        "new_bidding_opens_at": payload.new_bidding_opens_at,
        "new_viewing_from": payload.new_viewing_from,
        "new_viewing_to": payload.new_viewing_to,
        "reason": payload.reason,
        "sms_text": payload.sms_text,
    }
    change = await repo.insert_change(handle, data)
    approval_id = await approvals_repo.insert_request(handle, {
        "type": "auction_change",
        "subject_type": "auction_change",
        "subject_id": str(change["id"]),
        "payload_before": None,
        "payload_after": None,
        "reason": payload.reason,
        "evidence_document_id": None,
        "requested_by": handle.ctx.actor_id,
    })
    approval = await approvals_repo.get_request(handle, approval_id)
    return {"auction_change": change, "approval_request": approval}


async def apply_change(handle: TxHandle, auction_id: str, change_id: str, payload) -> dict:
    existing = await get_auction(handle, auction_id)
    if not is_uuid(change_id) or not is_uuid(payload.approval_id):
        raise DomainError(404, "not_found", "Auction change not found")
    change = await repo.get_change(handle, change_id)
    if change is None or str(change["auction_id"]) != auction_id:
        raise DomainError(404, "not_found", "Auction change not found")
    if change["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Auction change is already {change['status']}")
    handle.ctx.approval_id = payload.approval_id
    handle.ctx.reason = change["reason"]
    await bind_actor(handle)
    updated = await repo.apply_change(handle, change_id, payload.approval_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Auction change is no longer pending")
    if change["kind"] == "cancel":
        await repo.cancel_auction(handle, auction_id, change["reason"])
    else:
        dates = {}
        if change["new_auction_date"] is not None:
            dates["auction_date"] = change["new_auction_date"]
        if change["new_bidding_opens_at"] is not None:
            dates["bidding_opens_at"] = change["new_bidding_opens_at"]
        if change["new_viewing_from"] is not None:
            dates["viewing_from"] = change["new_viewing_from"]
        if change["new_viewing_to"] is not None:
            dates["viewing_to"] = change["new_viewing_to"]
        merged = {**existing, **dates}
        errors = _schedule_errors(merged)
        if errors:
            raise DomainError(422, "validation_failed", "The new schedule has validation errors", {"errors": errors})
        if not await repo.update_auction_dates(handle, auction_id, dates):
            raise DomainError(409, "invalid_state", "Auction can no longer be changed")
    return await _detail(handle, auction_id)


async def reject_change(handle: TxHandle, auction_id: str, change_id: str, payload) -> dict:
    await get_auction(handle, auction_id)
    if not is_uuid(change_id):
        raise DomainError(404, "not_found", "Auction change not found")
    change = await repo.get_change(handle, change_id)
    if change is None or str(change["auction_id"]) != auction_id:
        raise DomainError(404, "not_found", "Auction change not found")
    if change["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Auction change is already {change['status']}")
    handle.ctx.reason = payload.note
    await bind_actor(handle)
    updated = await repo.reject_change(handle, change_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Auction change is no longer pending")
    return updated


async def public_list_auctions(handle: TxHandle, page: PageParams, q: str | None) -> dict:
    return await repo.public_list_auctions(handle, page, q)


async def public_get_auction(handle: TxHandle, auction_id: str) -> dict:
    if not is_uuid(auction_id):
        raise DomainError(404, "not_found", "Auction not found")
    auction = await repo.public_get_auction(handle, auction_id)
    if auction is None:
        raise DomainError(404, "not_found", "Auction not found")
    auction["lots"] = await lots_repo.list_public_lots_for_auction(handle, auction_id)
    return auction
