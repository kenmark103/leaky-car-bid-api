from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.core.security import encrypt_field
from app.modules.approvals import service as approvals_service
from app.modules.consignors import repo


async def _get(handle: TxHandle, consignor_id: str) -> dict:
    if not is_uuid(consignor_id):
        raise DomainError(404, "not_found", "Consignor not found")
    row = await repo.get_consignor(handle, consignor_id)
    if row is None:
        raise DomainError(404, "not_found", "Consignor not found")
    return row


async def detail(handle: TxHandle, consignor_id: str) -> dict:
    row = await _get(handle, consignor_id)
    row["commission_terms"] = await repo.list_terms(handle, consignor_id)
    row["bank_accounts"] = await repo.list_banks(handle, consignor_id)
    return row


async def list_consignors(handle: TxHandle, page: PageParams, q: str | None, status: str | None) -> dict:
    return await repo.list_consignors(handle, page, q, status)


async def create_consignor(handle: TxHandle, payload) -> dict:
    row = await repo.insert_consignor(handle, payload.model_dump())
    return await detail(handle, str(row["id"]))


async def update_consignor(handle: TxHandle, consignor_id: str, payload) -> dict:
    existing = await _get(handle, consignor_id)
    data = payload.model_dump()
    if existing["status"] != "active":
        raise DomainError(409, "invalid_state", "A deactivated consignor cannot be edited")
    row = await repo.update_consignor(handle, consignor_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Consignor was changed by someone else; reload and retry")
    return await detail(handle, consignor_id)


async def deactivate_consignor(handle: TxHandle, consignor_id: str, payload, row_version: int | None = None) -> dict:
    existing = await _get(handle, consignor_id)
    if existing["status"] != "active":
        raise DomainError(409, "invalid_state", "Consignor is already deactivated")
    handle.ctx.reason = payload.reason
    await bind_actor(handle)
    row = await repo.deactivate_consignor(handle, consignor_id, handle.ctx.actor_id, payload.reason, row_version)
    if row is None:
        if row_version is not None:
            raise DomainError(409, "stale_version", "Consignor was changed by someone else; reload and retry")
        raise DomainError(409, "invalid_state", "Consignor is already deactivated")
    return await detail(handle, consignor_id)


async def _active_consignor(handle: TxHandle, consignor_id: str) -> dict:
    consignor = await _get(handle, consignor_id)
    if consignor["status"] != "active":
        raise DomainError(422, "invalid_value", "Consignor is not active")
    return consignor


async def _document(handle: TxHandle, document_id: str, consignor_id: str | None = None, required: bool = False) -> dict | None:
    if document_id is None:
        if required:
            raise DomainError(422, "invalid_value", "A document is required")
        return None
    if not is_uuid(document_id):
        raise DomainError(422, "invalid_value", "document id must be a UUID")
    doc = await repo.get_document_owner(handle, document_id)
    if doc is None:
        raise DomainError(422, "invalid_reference", "Document does not exist")
    if consignor_id and doc["owner_type"] == "consignor" and str(doc["owner_id"]) != consignor_id:
        raise DomainError(422, "invalid_value", "Document belongs to another consignor")
    return doc


async def list_terms(handle: TxHandle, consignor_id: str) -> list[dict]:
    await _get(handle, consignor_id)
    return await repo.list_terms(handle, consignor_id)


async def create_term(handle: TxHandle, consignor_id: str, payload) -> dict:
    await _active_consignor(handle, consignor_id)
    if payload.effective_to is not None and payload.effective_to <= payload.effective_from:
        raise DomainError(422, "validation_failed", "effective_to must be after effective_from")
    await _document(handle, payload.agreement_document_id, consignor_id)
    term = await repo.insert_term(handle, {
        "consignor_id": consignor_id,
        "rate_pct": payload.rate_pct,
        "effective_from": payload.effective_from,
        "effective_to": payload.effective_to,
        "agreement_document_id": payload.agreement_document_id,
    })
    approval_id = await _request_approval(handle, "commission_change", "consignor_commission_term", str(term["id"]), payload.reason, payload.agreement_document_id)
    approval = await approvals_service.get_request(handle, approval_id)
    return {"commission_term": term, "approval_request": approval}


async def _request_approval(handle: TxHandle, type_code: str, subject_type: str, subject_id: str, reason: str, document_id: str | None) -> str:
    from app.modules.approvals import repo as approvals_repo

    return await approvals_repo.insert_request(handle, {
        "type": type_code,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "payload_before": None,
        "payload_after": None,
        "reason": reason,
        "evidence_document_id": document_id,
        "requested_by": handle.ctx.actor_id,
    })


async def activate_term(handle: TxHandle, consignor_id: str, term_id: str, payload) -> dict:
    await _get(handle, consignor_id)
    if not is_uuid(term_id) or not is_uuid(payload.approval_id):
        raise DomainError(404, "not_found", "Commission term not found")
    term = await repo.get_term(handle, term_id)
    if term is None or str(term["consignor_id"]) != consignor_id:
        raise DomainError(404, "not_found", "Commission term not found")
    if term["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Commission term is already {term['status']}")
    handle.ctx.approval_id = payload.approval_id
    handle.ctx.reason = "Activate commission terms"
    await bind_actor(handle)
    await repo.supersede_terms(handle, consignor_id, term_id)
    updated = await repo.activate_term(handle, term_id, payload.approval_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Commission term is no longer pending")
    return updated


async def reject_term(handle: TxHandle, consignor_id: str, term_id: str) -> dict:
    await _get(handle, consignor_id)
    if not is_uuid(term_id):
        raise DomainError(404, "not_found", "Commission term not found")
    term = await repo.get_term(handle, term_id)
    if term is None or str(term["consignor_id"]) != consignor_id:
        raise DomainError(404, "not_found", "Commission term not found")
    if term["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Commission term is already {term['status']}")
    updated = await repo.reject_term(handle, term_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Commission term is no longer pending")
    return updated


async def list_banks(handle: TxHandle, consignor_id: str) -> list[dict]:
    await _get(handle, consignor_id)
    return await repo.list_banks(handle, consignor_id)


def _normalise_account_number(value: str) -> str:
    cleaned = "".join(ch for ch in value.strip() if not ch.isspace())
    if len(cleaned) < 4:
        raise DomainError(422, "validation_failed", "account_number must have at least 4 characters")
    return cleaned


async def create_bank(handle: TxHandle, consignor_id: str, payload) -> dict:
    await _active_consignor(handle, consignor_id)
    await _document(handle, payload.letter_document_id, consignor_id, required=True)
    account_number = _normalise_account_number(payload.account_number)
    encrypted = encrypt_field(account_number)
    bank = await repo.insert_bank(handle, {
        "consignor_id": consignor_id,
        "bank_name": payload.bank_name,
        "branch": payload.branch,
        "account_name": payload.account_name,
        "account_number_enc": encrypted,
        "account_last4": account_number[-4:],
        "letter_document_id": payload.letter_document_id,
        "effective_from": payload.effective_from,
    })
    approval_id = await _request_approval(handle, "consignor_bank", "consignor_bank_account", str(bank["id"]), payload.reason, payload.letter_document_id)
    approval = await approvals_service.get_request(handle, approval_id)
    return {"bank_account": bank, "approval_request": approval}


async def activate_bank(handle: TxHandle, consignor_id: str, bank_id: str, payload) -> dict:
    await _get(handle, consignor_id)
    if not is_uuid(bank_id) or not is_uuid(payload.approval_id):
        raise DomainError(404, "not_found", "Bank account not found")
    bank = await repo.get_bank(handle, bank_id)
    if bank is None or str(bank["consignor_id"]) != consignor_id:
        raise DomainError(404, "not_found", "Bank account not found")
    if bank["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Bank account is already {bank['status']}")
    handle.ctx.approval_id = payload.approval_id
    handle.ctx.reason = "Activate consignor bank account"
    await bind_actor(handle)
    await repo.supersede_banks(handle, consignor_id, bank_id)
    updated = await repo.activate_bank(handle, bank_id, payload.approval_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Bank account is no longer pending")
    return updated


async def reject_bank(handle: TxHandle, consignor_id: str, bank_id: str) -> dict:
    await _get(handle, consignor_id)
    if not is_uuid(bank_id):
        raise DomainError(404, "not_found", "Bank account not found")
    bank = await repo.get_bank(handle, bank_id)
    if bank is None or str(bank["consignor_id"]) != consignor_id:
        raise DomainError(404, "not_found", "Bank account not found")
    if bank["status"] != "pending":
        raise DomainError(409, "invalid_state", f"Bank account is already {bank['status']}")
    updated = await repo.reject_bank(handle, bank_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Bank account is no longer pending")
    return updated
