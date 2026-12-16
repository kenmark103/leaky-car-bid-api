import hashlib
from datetime import UTC, datetime, timezone

from sqlalchemy import text

from app.core.config import get_settings
from app.core.deps import TxHandle, assert_yard_access
from app.core.errors import DomainError
from app.core.ids import is_uuid, new_uuid
from app.core.pagination import PageParams
from app.integrations.storage import get_storage
from app.modules.documents import repo


async def _assert_owner_scope(handle: TxHandle, owner_type: str, owner_id: str) -> None:
    if owner_type != "listing":
        return
    listing = (await handle.conn.execute(text(
        "SELECT yard_id FROM lb.listings WHERE id = CAST(:id AS uuid)"
    ), {"id": owner_id})).mappings().first()
    if listing is None:
        raise DomainError(404, "not_found", "Listing not found")
    await assert_yard_access(handle, str(listing["yard_id"]))


def _ext(filename: str | None) -> str:
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[1].lower()
        if ext.isalnum() and len(ext) <= 5:
            return ext
    return "bin"


async def upload_document(handle: TxHandle, *, owner_type: str, owner_id: str, kind: str, visibility: str, data: bytes, filename: str, mime_type: str, supersedes_id: str | None, signed: bool = False) -> dict:
    if not is_uuid(owner_id):
        raise DomainError(422, "invalid_value", "owner_id must be a UUID")
    await _assert_owner_scope(handle, owner_type, owner_id)
    settings = get_settings()
    if not data:
        raise DomainError(422, "invalid_value", "Uploaded file is empty")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise DomainError(413, "payload_too_large", "Uploaded file is too large")
    if supersedes_id is not None:
        if not is_uuid(supersedes_id):
            raise DomainError(422, "invalid_value", "supersedes_id must be a UUID")
        old = await repo.get_document(handle, supersedes_id)
        if old is None:
            raise DomainError(422, "invalid_reference", "Document being superseded does not exist")
        if old["owner_type"] != owner_type or str(old["owner_id"]) != owner_id:
            raise DomainError(422, "invalid_value", "A new document version must belong to the same owner")
    key = f"documents/{owner_type}/{owner_id}/{new_uuid()}.{_ext(filename)}"
    await get_storage().put(data, key)
    row = await repo.insert_document(handle, {
        "owner_type": owner_type,
        "owner_id": owner_id,
        "kind": kind,
        "visibility": visibility,
        "storage_key": key,
        "filename": filename or f"{kind}.{_ext(filename)}",
        "mime_type": mime_type or "application/octet-stream",
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "signed": signed,
        "supersedes_id": supersedes_id,
    })
    row.pop("sha256", None)
    row["url"] = get_storage().signed_url(row["storage_key"])
    return row


async def list_documents(handle: TxHandle, page: PageParams, owner_type: str | None, owner_id: str | None, kind: str | None) -> dict:
    if owner_id and not is_uuid(owner_id):
        raise DomainError(422, "invalid_value", "owner_id must be a UUID")
    if owner_type and owner_id:
        await _assert_owner_scope(handle, owner_type, owner_id)
    result = await repo.list_documents(handle, page, owner_type, owner_id, kind)
    for item in result["items"]:
        item.pop("sha256", None)
        item["url"] = get_storage().signed_url(item["storage_key"])
    return result


async def get_document(handle: TxHandle, document_id: str) -> dict:
    if not is_uuid(document_id):
        raise DomainError(404, "not_found", "Document not found")
    row = await repo.get_document(handle, document_id)
    if row is None:
        raise DomainError(404, "not_found", "Document not found")
    await _assert_owner_scope(handle, str(row["owner_type"]), str(row["owner_id"]))
    row.pop("sha256", None)
    row["url"] = get_storage().signed_url(row["storage_key"])
    row["previous_versions"] = await repo.older_versions(handle, document_id)
    row["newer_versions"] = await repo.newer_versions(handle, document_id)
    return row


async def update_document(handle: TxHandle, document_id: str, payload) -> dict:
    existing = await get_document(handle, document_id)
    data = payload.model_dump()
    if payload.signed and payload.signed_at is None and not existing["signed"]:
        data["signed_at"] = datetime.now(UTC)
    row = await repo.update_document(handle, document_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Document was changed by someone else; reload and retry")
    row.pop("sha256", None)
    row["url"] = get_storage().signed_url(row["storage_key"])
    return row


async def list_my_documents(handle: TxHandle) -> list[dict]:
    rows = await repo.list_bidder_documents(handle, str(handle.bidder["id"]))
    for row in rows:
        row.pop("sha256", None)
        row["url"] = get_storage().signed_url(row["storage_key"])
    return rows
