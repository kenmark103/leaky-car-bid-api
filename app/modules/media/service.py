import hashlib

from app.core.config import get_settings
from app.core.deps import TxHandle, assert_yard_access
from app.core.errors import DomainError
from app.core.ids import is_uuid, new_uuid
from app.core.security import sha256_hex
from app.integrations.storage import get_storage, strip_exif
from app.modules.media import repo

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_VIDEO_MIMES = {"video/mp4", "video/quicktime", "video/webm"}


def _content_mime(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "video/mp4"
    return None


def _public_row(row: dict) -> dict:
    row = dict(row)
    row.pop("sha256", None)
    storage_key = row.pop("storage_key", None)
    if storage_key:
        row["url"] = get_storage().signed_url(storage_key)
    return row


async def _listing(handle: TxHandle, listing_id: str) -> dict:
    if not is_uuid(listing_id):
        raise DomainError(404, "not_found", "Listing not found")
    listing = await repo.listing_info(handle, listing_id)
    if listing is None:
        raise DomainError(404, "not_found", "Listing not found")
    await assert_yard_access(handle, str(listing["yard_id"]))
    return listing


def _extension(filename: str | None, mime: str) -> str:
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[1].lower()
        if ext.isalnum() and len(ext) <= 5:
            return ext
    return {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "video/mp4": "mp4", "video/quicktime": "mov", "video/webm": "webm"}.get(mime, "bin")


async def upload_media(handle: TxHandle, listing_id: str, kind: str, shot_type_code: str | None, sort_order: int | None, data: bytes, filename: str | None, mime_type: str, capture_id: str | None = None, capture_revision: int = 1, captured_at=None) -> dict:
    listing = await _listing(handle, listing_id)
    if listing["status"] in ("sold", "withdrawn"):
        raise DomainError(409, "invalid_state", "Media cannot be added to a listing in this status")
    if kind == "photo" and mime_type not in ALLOWED_IMAGE_MIMES:
        raise DomainError(422, "invalid_value", "Photos must be JPEG, PNG or WebP")
    if kind == "video" and mime_type not in ALLOWED_VIDEO_MIMES:
        raise DomainError(422, "invalid_value", "Videos must be MP4, QuickTime or WebM")
    if kind not in ("photo", "video"):
        raise DomainError(422, "invalid_value", "kind must be photo or video")
    if capture_id is not None and not is_uuid(capture_id):
        raise DomainError(422, "invalid_value", "capture_id must be a UUID")
    capture_id = capture_id or str(new_uuid())
    if capture_revision < 1:
        raise DomainError(422, "invalid_value", "capture_revision must be at least 1")
    settings = get_settings()
    if not data:
        raise DomainError(422, "invalid_value", "Uploaded file is empty")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise DomainError(413, "payload_too_large", "Uploaded file is too large")
    detected = _content_mime(data)
    if detected is None or (detected != mime_type and not (mime_type == "video/quicktime" and detected == "video/mp4")):
        raise DomainError(422, "invalid_value", "The file content does not match its declared media type")
    if shot_type_code is not None and not await repo.shot_type_exists(handle, shot_type_code):
        raise DomainError(422, "invalid_reference", "Shot type does not exist")
    processed, stripped = strip_exif(data) if kind == "photo" else (data, False)
    digest = hashlib.sha256(processed).hexdigest()
    existing = await repo.get_capture(handle, listing_id, capture_id)
    if existing is not None:
        if existing["sha256"] != digest:
            raise DomainError(409, "idempotency_conflict", "capture_id was already used for different media")
        return _public_row(existing)
    if shot_type_code is not None:
        latest_revision = await repo.latest_capture_revision(handle, listing_id, shot_type_code)
        if latest_revision is not None and latest_revision > capture_revision:
            raise DomainError(409, "stale_capture", "This capture is older than the latest saved capture")
    key = f"listings/{listing_id}/{new_uuid()}.{_extension(filename, mime_type)}"
    await get_storage().put(processed, key)
    row = await repo.insert_media(handle, {
        "listing_id": listing_id,
        "kind": kind,
        "shot_type_code": shot_type_code,
        "storage_key": key,
        "original_filename": filename,
        "mime_type": mime_type,
        "size_bytes": len(processed),
        "sha256": hashlib.sha256(processed).hexdigest(),
        "exif_stripped": stripped or kind == "photo",
        "sort_order": sort_order,
        "capture_id": capture_id,
        "capture_revision": capture_revision,
        "captured_at": captured_at,
    })
    return _public_row(row)


async def list_media(handle: TxHandle, listing_id: str) -> list[dict]:
    await _listing(handle, listing_id)
    rows = await repo.list_media(handle, listing_id)
    return [_public_row(row) for row in rows]


async def update_media(handle: TxHandle, media_id: str, payload) -> dict:
    media = await repo.get_media(handle, media_id) if is_uuid(media_id) else None
    if media is None:
        raise DomainError(404, "not_found", "Media not found")
    await _listing(handle, str(media["listing_id"]))
    data = payload.model_dump()
    if payload.shot_type_code is not None and not await repo.shot_type_exists(handle, payload.shot_type_code):
        raise DomainError(422, "invalid_reference", "Shot type does not exist")
    row = await repo.update_media(handle, media_id, data)
    if row is None:
        raise DomainError(409, "stale_version", "Media was changed by someone else; reload and retry")
    return _public_row(row)


async def create_damage_point(handle: TxHandle, listing_id: str, payload) -> dict:
    await _listing(handle, listing_id)
    return await repo.insert_damage(handle, listing_id, payload.model_dump())


async def update_damage_point(handle: TxHandle, damage_id: str, payload) -> dict:
    damage = await repo.get_damage(handle, damage_id) if is_uuid(damage_id) else None
    if damage is None:
        raise DomainError(404, "not_found", "Damage point not found")
    await _listing(handle, str(damage["listing_id"]))
    row = await repo.update_damage(handle, damage_id, payload.model_dump())
    if row is None:
        raise DomainError(409, "stale_version", "Damage point was changed by someone else; reload and retry")
    return row


async def create_condition_item(handle: TxHandle, listing_id: str, payload) -> dict:
    await _listing(handle, listing_id)
    return await repo.insert_condition(handle, listing_id, payload.model_dump())


async def update_condition_item(handle: TxHandle, item_id: str, payload) -> dict:
    item = await repo.get_condition(handle, item_id) if is_uuid(item_id) else None
    if item is None:
        raise DomainError(404, "not_found", "Condition item not found")
    await _listing(handle, str(item["listing_id"]))
    row = await repo.update_condition(handle, item_id, payload.model_dump())
    if row is None:
        raise DomainError(409, "stale_version", "Condition item was changed by someone else; reload and retry")
    return row
