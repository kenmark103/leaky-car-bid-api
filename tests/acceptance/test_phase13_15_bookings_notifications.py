"""Focused acceptance checks for Tasks 13-15 booking and delivery behavior."""

from types import SimpleNamespace

import pytest

from app.core.errors import DomainError
from app.modules.bookings import schemas, service

pytestmark = pytest.mark.acceptance


def handle():
    return SimpleNamespace(
        ctx=SimpleNamespace(actor_id="staff-1"),
        staff={"yard_ids": ["yard-1"]},
        bidder={"id": "bidder-1"},
    )


@pytest.mark.asyncio
async def test_task13_booking_create_replays_and_rejects_changed_payload(monkeypatch):
    state = {"existing": None, "created": 0}

    async def existing(*args):
        return state["existing"]

    async def book(*args, **kwargs):
        state["created"] += 1
        return {"booking_id": "booking-1", "booked": True, "reason": None}

    async def put(*args):
        return None

    async def notify(*args):
        return {"id": "notification-1"}

    monkeypatch.setattr(service.repo, "get_idempotency", existing)
    monkeypatch.setattr(service.repo, "book", book)
    monkeypatch.setattr(service.repo, "put_idempotency", put)
    monkeypatch.setattr(service.notifications_service, "enqueue_booking_notification", notify)
    payload = schemas.BookingCreate(yard_id="yard-1", starts_at="2027-01-01T10:00:00Z")

    bidder_handle = handle()
    bidder_handle.staff = None
    first = await service.create(bidder_handle, "bidder-1", payload, key="booking-key")
    state["existing"] = {"request_hash": service.hashlib.sha256(service.json.dumps(payload.model_dump(), sort_keys=True, default=str).encode()).hexdigest(), "booking_id": "booking-1"}
    replay = await service.create(bidder_handle, "bidder-1", payload, key="booking-key")
    assert first["booking_id"] == replay["booking_id"]
    assert state["created"] == 1

    state["existing"] = {"request_hash": "different", "booking_id": "booking-1"}
    with pytest.raises(DomainError) as denied:
        await service.create(bidder_handle, "bidder-1", payload, key="booking-key")
    assert denied.value.code == "idempotency_conflict"


@pytest.mark.asyncio
async def test_task14_clerk_action_requires_current_booking_version_and_yard(monkeypatch):
    async def booking(*args):
        return {"id": "booking-1", "yard_id": "yard-1", "status": "booked"}

    captured = {}

    async def action(*args):
        captured["row_version"] = args[-1]

    async def yard(*args):
        return None

    monkeypatch.setattr(service.repo, "get_booking", booking)
    monkeypatch.setattr(service.repo, "action", action)
    monkeypatch.setattr(service, "assert_yard_access", yard)
    with pytest.raises(DomainError) as denied:
        await service.clerk_action(handle(), "booking-1", "check_in", schemas.BookingAction(row_version=4))
    assert captured["row_version"] == 4
    assert denied.value.code == "stale_version"


def test_task15_worker_contract_is_durable_and_retryable():
    from pathlib import Path

    migration = Path("db/extensions/013_booking_lifecycle_notifications.sql").read_text(encoding="utf-8")
    worker = Path("app/modules/notifications/service.py").read_text(encoding="utf-8")
    assert "viewing_booking_outbox" in migration
    assert "FOR UPDATE OF n SKIP LOCKED" in worker
    assert "status = 'failed'" in worker
    assert "provider_message_id" in worker
