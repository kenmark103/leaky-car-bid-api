"""Task 10 acceptance checks for listing lifecycle hardening."""

from types import SimpleNamespace

import pytest

from app.core.context import RequestContext
from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.modules.listings import schemas, service

pytestmark = pytest.mark.acceptance


def _handle():
    return TxHandle(
        conn=None,
        ctx=RequestContext(actor_id="staff-1", actor_role="clerk"),
        pool="backoffice",
        staff={"yard_ids": ["11111111-1111-1111-1111-111111111111"]},
    )


def _create_payload():
    return schemas.ListingCreate(
        vehicle_id="22222222-2222-2222-2222-222222222222",
        consignor_id="33333333-3333-3333-3333-333333333333",
        yard_id="11111111-1111-1111-1111-111111111111",
    )


async def test_phase10_same_create_key_replays_one_draft(monkeypatch):
    state = {"previous": None, "inserted": 0}

    async def fake_get(handle, scope, key):
        return state["previous"]

    async def fake_insert(handle, data):
        state["inserted"] += 1
        return "44444444-4444-4444-4444-444444444444"

    async def fake_detail(handle, listing_id):
        return {"id": listing_id, "status": "draft"}

    monkeypatch.setattr(service.repo, "lock_create_idempotency", lambda *args: _done())
    monkeypatch.setattr(service.repo, "get_create_idempotency", fake_get)
    monkeypatch.setattr(service.repo, "vehicle_exists", lambda *args: _true())
    monkeypatch.setattr(service.repo, "consignor_status", lambda *args: _value("active"))
    monkeypatch.setattr(service.repo, "yard_status", lambda *args: _value("active"))
    monkeypatch.setattr(service.repo, "insert_listing", fake_insert)
    monkeypatch.setattr(service.repo, "insert_status_event", lambda *args: _done())
    monkeypatch.setattr(service.repo, "put_create_idempotency", lambda *args: _done())
    monkeypatch.setattr(service, "_detail", fake_detail)

    first = await service.create_listing(_handle(), _create_payload(), "listing-key")
    state["previous"] = {
        "request_hash": service.hashlib.sha256(
            service.json.dumps({**_create_payload().model_dump(), "import_row_id": None}, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest(),
        "listing_id": first["id"],
    }
    second = await service.create_listing(_handle(), _create_payload(), "listing-key")

    assert first["id"] == second["id"]
    assert state["inserted"] == 1


async def test_phase10_reusing_create_key_with_changed_payload_is_refused(monkeypatch):
    monkeypatch.setattr(service.repo, "lock_create_idempotency", lambda *args: _done())
    monkeypatch.setattr(service.repo, "get_create_idempotency", lambda *args: _value({"request_hash": "different", "listing_id": "44444444-4444-4444-4444-444444444444"}))

    with pytest.raises(DomainError) as denied:
        await service.create_listing(_handle(), _create_payload(), "listing-key")
    assert denied.value.code == "idempotency_conflict"


async def test_phase10_submit_uses_row_version_and_returns_stale_conflict(monkeypatch):
    captured = {}
    listing = {"status": "draft", "discarded_at": None}

    async def fake_get(handle, listing_id):
        return listing

    async def fake_validation(handle, value):
        return []

    async def fake_submit(handle, listing_id, actor_id, row_version):
        captured["row_version"] = row_version

    monkeypatch.setattr(service, "get_listing", fake_get)
    monkeypatch.setattr(service, "_validation_errors", fake_validation)
    monkeypatch.setattr(service.repo, "set_submitted", fake_submit)

    with pytest.raises(DomainError) as denied:
        await service.submit_listing(_handle(), "44444444-4444-4444-4444-444444444444", schemas.ListingTransition(row_version=7))
    assert captured["row_version"] == 7
    assert denied.value.code == "stale_version"


async def test_phase10_published_listing_exposes_permitted_workflow_actions(monkeypatch):
    async def fake_validation(handle, listing):
        return []

    monkeypatch.setattr(service, "_validation_errors", fake_validation)
    blockers, actions = await service._workflow_state(_handle(), {"status": "published", "discarded_at": None})
    assert blockers == []
    assert actions == ["withdraw", "add_to_auction"]


async def _done():
    return None


async def _true():
    return True


async def _value(value):
    return value
