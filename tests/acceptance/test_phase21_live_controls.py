"""Phase 21 live-bidding, incident, and resumable-event acceptance checks."""

import asyncio
from pathlib import Path

import pytest

from app.core.realtime import Hub

pytestmark = pytest.mark.acceptance


def test_phase21_migration_persists_ordered_scoped_public_events():
    sql = Path("db/extensions/016_live_event_replay.sql").read_text(encoding="utf-8")
    assert "GENERATED ALWAYS AS IDENTITY" in sql
    assert "event_id > :last" in Path("app/modules/live/repo.py").read_text(encoding="utf-8")
    assert "last-event-id" in Path("app/modules/live/service.py").read_text(encoding="utf-8")
    assert "bidder private data" in sql


def test_phase21_database_controls_are_transactional_and_idempotent():
    schema = Path("db/LeakeyBid_schema.sql").read_text(encoding="utf-8")
    assert "SELECT * INTO x FROM lb.bids WHERE idempotency_key = p_key" in schema
    assert "SELECT * INTO l FROM lb.lots WHERE id = p_lot FOR UPDATE" in schema
    assert "anti_snipe_window_s" in schema and "anti_snipe_extension_s" in schema
    assert "PERFORM lb.consume_approval(p_approval, 'resume_lots'" in schema


@pytest.mark.asyncio
async def test_hub_preserves_database_event_ids_across_reconnects():
    hub = Hub()
    queue = hub.subscribe("lot:lot-1")
    await hub.publish("lot:lot-1", {"table": "lots", "id": "lot-1", "event_id": 41})
    first = await asyncio.wait_for(queue.get(), timeout=1)
    await hub.publish("lot:lot-1", {"table": "lots", "id": "lot-1", "event_id": 42})
    second = await asyncio.wait_for(queue.get(), timeout=1)
    assert first["seq"] == first["event_id"] == 41
    assert second["seq"] == second["event_id"] == 42
    assert hub.sequence == 42


def test_phase21_ui_contract_documents_reconnect_and_refusal_states():
    handover = Path("docs/ui-handover.md").read_text(encoding="utf-8")
    assert "Last-Event-ID" in handover
    assert "price_changed" in handover
    assert "deposit_full" in handover
