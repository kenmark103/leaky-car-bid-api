from app.core.deps import TxHandle, bind_actor
from app.core.errors import DomainError
from app.core.ids import is_uuid
from app.core.pagination import PageParams
from app.modules.content import repo


async def public_terms(handle: TxHandle, page: PageParams) -> dict:
    return await repo.list_terms(handle, page, ["published"])


async def public_current_terms(handle: TxHandle) -> dict:
    row = await repo.current_terms(handle)
    if row is None:
        raise DomainError(404, "not_found", "No published terms version")
    return row


async def public_get_terms(handle: TxHandle, version_id: str) -> dict:
    if not is_uuid(version_id):
        raise DomainError(404, "not_found", "Terms version not found")
    row = await repo.get_terms(handle, version_id)
    if row is None or row["status"] not in ("published", "superseded"):
        raise DomainError(404, "not_found", "Terms version not found")
    return row


async def admin_terms(handle: TxHandle, page: PageParams) -> dict:
    return await repo.list_terms(handle, page, None)


async def admin_get_terms(handle: TxHandle, version_id: str) -> dict:
    if not is_uuid(version_id):
        raise DomainError(404, "not_found", "Terms version not found")
    row = await repo.get_terms(handle, version_id)
    if row is None:
        raise DomainError(404, "not_found", "Terms version not found")
    return row


async def create_terms(handle: TxHandle, payload) -> dict:
    if payload.document_id and not is_uuid(payload.document_id):
        raise DomainError(422, "invalid_value", "document_id must be a UUID")
    version_no = await repo.next_terms_version_no(handle)
    return await repo.insert_terms(handle, version_no, payload.model_dump())


async def update_terms(handle: TxHandle, version_id: str, payload) -> dict:
    existing = await admin_get_terms(handle, version_id)
    if existing["status"] not in ("draft", "pending_legal"):
        raise DomainError(409, "invalid_state", "Only a draft or pending_legal terms version can be edited")
    data = payload.model_dump()
    if payload.document_id is not None and not is_uuid(payload.document_id):
        raise DomainError(422, "invalid_value", "document_id must be a UUID")
    row = await repo.update_terms(handle, version_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Terms version was changed by someone else; reload and retry")
    return row


async def publish_terms(handle: TxHandle, version_id: str) -> dict:
    await admin_get_terms(handle, version_id)
    row = await repo.publish_terms(handle, version_id, handle.ctx.actor_id)
    if row is None:
        raise DomainError(409, "invalid_state", "Only a draft or pending_legal terms version can be published")
    return row


async def accept_terms(handle: TxHandle, version_id: str) -> dict:
    if not is_uuid(version_id):
        raise DomainError(404, "not_found", "Terms version not found")
    version = await repo.get_terms(handle, version_id)
    if version is None:
        raise DomainError(404, "not_found", "Terms version not found")
    if version["status"] == "superseded":
        version = await repo.current_terms(handle)
        version_id = str(version["id"])
    if version["status"] != "published":
        raise DomainError(409, "invalid_state", "Only published terms can be accepted")
    bidder_id = str(handle.bidder["id"])
    existing = await repo.find_acceptance(handle, bidder_id, version_id)
    if existing:
        return existing
    return await repo.insert_acceptance(handle, bidder_id, version_id, handle.ctx.ip, handle.ctx.user_agent)


async def list_acceptances(handle: TxHandle) -> list[dict]:
    return await repo.list_acceptances(handle, str(handle.bidder["id"]))


async def public_faqs(handle: TxHandle, page: PageParams, topic: str | None) -> dict:
    return await repo.list_faqs(handle, page, topic, ["published"])


async def admin_faqs(handle: TxHandle, page: PageParams, topic: str | None) -> dict:
    return await repo.list_faqs(handle, page, topic, None)


async def create_faq(handle: TxHandle, payload) -> dict:
    return await repo.insert_faq(handle, payload.model_dump())


async def update_faq(handle: TxHandle, faq_id: str, payload) -> dict:
    if not is_uuid(faq_id) or await repo.get_faq(handle, faq_id) is None:
        raise DomainError(404, "not_found", "FAQ not found")
    row = await repo.update_faq(handle, faq_id, payload.model_dump())
    if row is None:
        raise DomainError(409, "stale_version", "FAQ was changed by someone else; reload and retry")
    return row
