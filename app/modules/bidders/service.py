from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.core.security import encrypt_field, hash_id_number
from app.modules.bidders import repo


async def list_bidders(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    return await repo.list_bidders(handle, page, q, status)


async def get_bidder(handle: TxHandle, bidder_id: str) -> dict:
    if not is_uuid(bidder_id):
        raise DomainError(404, "not_found", "Bidder not found")
    row = await repo.get_bidder(handle, bidder_id)
    if row is None:
        raise DomainError(404, "not_found", "Bidder not found")
    return row


async def suspend(handle: TxHandle, bidder_id: str, reason: str) -> dict:
    await get_bidder(handle, bidder_id)
    handle.ctx.reason = reason
    await bind_actor(handle)
    row = await repo.suspend(handle, bidder_id, reason, handle.ctx.actor_id)
    if row is None:
        raise DomainError(409, "invalid_state", "Only an active bidder can be suspended")
    return row


async def reinstate(handle: TxHandle, bidder_id: str) -> dict:
    await get_bidder(handle, bidder_id)
    row = await repo.reinstate(handle, bidder_id)
    if row is None:
        raise DomainError(409, "invalid_state", "Only a suspended bidder can be reinstated")
    return row


async def close(handle: TxHandle, bidder_id: str, reason: str) -> dict:
    await get_bidder(handle, bidder_id)
    if await repo.has_balance(handle, bidder_id):
        raise DomainError(409, "bidder_has_balance", "Bidder still holds a deposit or owes money")
    handle.ctx.reason = reason
    await bind_actor(handle)
    row = await repo.set_closed(handle, bidder_id, reason)
    if row is None:
        raise DomainError(409, "invalid_state", "Bidder account is already closed")
    return row


async def correct(handle: TxHandle, bidder_id: str, payload) -> dict:
    existing = await get_bidder(handle, bidder_id)
    fields = payload.model_dump(exclude_unset=True, exclude={"reason"})
    if not any(v is not None for v in fields.values()):
        raise DomainError(422, "invalid_value", "Provide at least one field to correct")
    params = {
        "p_bidder": bidder_id,
        "p_full_name": payload.full_name.strip() if payload.full_name else None,
        "p_email": str(payload.email).lower() if payload.email else None,
        "p_mobile": payload.mobile_e164,
        "p_id_type": payload.id_type,
        "p_id_number_enc": None,
        "p_id_number_hash": None,
        "p_id_last4": None,
        "p_id_country": payload.id_country.upper() if payload.id_country else None,
        "p_company_name": payload.company_name.strip() if payload.company_name else None,
        "p_kra_pin": payload.kra_pin.upper() if payload.kra_pin else None,
        "p_registration_no": payload.registration_no,
    }
    if payload.id_number:
        normalized = "".join(payload.id_number.split()).upper()
        params["p_id_number_enc"] = encrypt_field(normalized)
        params["p_id_number_hash"] = hash_id_number(normalized)
        params["p_id_last4"] = normalized[-4:]
    if (
        existing["kind"] == "individual"
        and any(v is not None for v in (payload.company_name, payload.kra_pin, payload.registration_no))
    ):
        raise DomainError(422, "invalid_value", "Company details only apply to company bidders")
    handle.ctx.reason = payload.reason
    await bind_actor(handle)
    await repo.correct_bidder(handle, params)
    return await get_bidder(handle, bidder_id)


async def anonymise(handle: TxHandle, bidder_id: str) -> dict:
    await get_bidder(handle, bidder_id)
    try:
        await repo.anonymise(handle, bidder_id)
    except Exception as exc:
        from app.core.errors import map_db_error
        raise map_db_error(exc)
    return await get_bidder(handle, bidder_id)


async def create_my_data_request(handle: TxHandle, payload) -> dict:
    return await repo.create_data_request(handle, str(handle.bidder["id"]), payload.type, payload.details)


async def list_my_data_requests(handle: TxHandle) -> list[dict]:
    return await repo.list_my_data_requests(handle, str(handle.bidder["id"]))


async def list_data_requests(handle: TxHandle, page: PageParams, status: str | None, req_type: str | None, bidder_id: str | None) -> dict:
    if bidder_id and not is_uuid(bidder_id):
        raise DomainError(422, "invalid_value", "bidder_id must be a UUID")
    return await repo.list_data_requests(handle, page, status, req_type, bidder_id)


async def resolve_data_request(handle: TxHandle, request_id: str, payload) -> dict:
    if not is_uuid(request_id):
        raise DomainError(404, "not_found", "Data request not found")
    if payload.export_document_id and not is_uuid(payload.export_document_id):
        raise DomainError(422, "invalid_value", "export_document_id must be a UUID")
    row = await repo.resolve_data_request(
        handle, request_id, payload.status, payload.outcome_note, payload.export_document_id, handle.ctx.actor_id
    )
    if row is None:
        existing = await repo.get_data_request(handle, request_id)
        if existing is None:
            raise DomainError(404, "not_found", "Data request not found")
        raise DomainError(409, "invalid_state", "Data request is already resolved")
    return row
