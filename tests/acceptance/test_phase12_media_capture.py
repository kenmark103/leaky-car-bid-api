"""Task 12 acceptance checks for safe media and offline capture."""

import pytest

from app.core.errors import DomainError
from app.modules.media import repo, service

pytestmark = pytest.mark.acceptance


class FakeStorage:
    def __init__(self):
        self.put_count = 0

    async def put(self, data, key):
        self.put_count += 1
        return f"/storage/{key}"

    def signed_url(self, key):
        return f"signed://{key}"


async def test_phase12_declared_mime_must_match_file_content(monkeypatch):
    monkeypatch.setattr(service, "_listing", lambda *args: _listing())
    with pytest.raises(DomainError) as denied:
        await service.upload_media(
            object(),
            "11111111-1111-1111-1111-111111111111",
            "photo",
            None,
            None,
            b"not-a-jpeg",
            "photo.jpg",
            "image/jpeg",
        )
    assert denied.value.code == "invalid_value"


async def test_phase12_capture_retry_replays_without_second_storage_write(monkeypatch):
    storage = FakeStorage()
    state = {"existing": None, "inserted": 0}
    data = b"\xff\xd8\xff\xe0capture"

    monkeypatch.setattr(service, "_listing", lambda *args: _listing())
    monkeypatch.setattr(service, "get_storage", lambda: storage)
    async def get_capture(*args):
        return state["existing"]

    monkeypatch.setattr(repo, "get_capture", get_capture)

    async def insert(handle, payload):
        state["inserted"] += 1
        state["existing"] = {
            "id": "media-1",
            "listing_id": payload["listing_id"],
            "capture_id": payload["capture_id"],
            "capture_revision": payload["capture_revision"],
            "kind": payload["kind"],
            "storage_key": payload["storage_key"],
            "sha256": payload["sha256"],
            "status": "uploaded",
        }
        return dict(state["existing"])

    monkeypatch.setattr(repo, "insert_media", insert)
    first = await service.upload_media(
        object(),
        "11111111-1111-1111-1111-111111111111",
        "photo",
        None,
        None,
        data,
        "photo.jpg",
        "image/jpeg",
        "22222222-2222-2222-2222-222222222222",
        3,
    )
    second = await service.upload_media(
        object(),
        "11111111-1111-1111-1111-111111111111",
        "photo",
        None,
        None,
        data,
        "photo.jpg",
        "image/jpeg",
        "22222222-2222-2222-2222-222222222222",
        3,
    )

    assert first["id"] == second["id"] == "media-1"
    assert first["url"].startswith("signed://")
    assert storage.put_count == 1
    assert state["inserted"] == 1


async def test_phase12_same_capture_id_with_changed_bytes_conflicts(monkeypatch):
    data = b"\xff\xd8\xff\xe0capture"
    monkeypatch.setattr(service, "_listing", lambda *args: _listing())
    monkeypatch.setattr(service, "get_storage", lambda: FakeStorage())
    async def get_capture(*args):
        return {"sha256": "different", "storage_key": "old.jpg"}

    monkeypatch.setattr(repo, "get_capture", get_capture)

    with pytest.raises(DomainError) as denied:
        await service.upload_media(
            object(),
            "11111111-1111-1111-1111-111111111111",
            "photo",
            None,
            None,
            data,
            "photo.jpg",
            "image/jpeg",
            "22222222-2222-2222-2222-222222222222",
            1,
        )
    assert denied.value.code == "idempotency_conflict"


async def _listing():
    return {"yard_id": "33333333-3333-3333-3333-333333333333", "status": "draft", "discarded_at": None}


def _existing(value):
    return value
