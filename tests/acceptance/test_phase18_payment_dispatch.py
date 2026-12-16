"""Task 18 crash-boundary and provider-contract acceptance checks (MOCK)."""

from pathlib import Path

import pytest

from app.integrations.mpesa import FakeMPesa
from app.workers import scheduler

pytestmark = pytest.mark.acceptance


def test_task18_migration_contains_commit_first_states_and_guards():
    sql = Path("db/extensions/015_payment_dispatch_outbox.sql").read_text(encoding="utf-8")
    for state in ("created", "dispatching", "pending", "succeeded", "failed", "unknown"):
        assert state in sql
    assert "claim_payment_dispatch" in sql
    assert "mark_stuck_payment_dispatches" in sql
    assert "payment_dispatch_outbox" in sql
    assert "unknown provider outcome" in sql


@pytest.mark.asyncio
async def test_provider_contract_has_stk_query_and_callback_token():
    provider = FakeMPesa()
    response = await provider.stk_push(
        msisdn="+254712345678", amount=100, reference="LB-1", description="test", callback_token="token"
    )
    query = await provider.stk_query(checkout_request_id=response["checkout_request_id"])
    assert query["status"] == "pending"
    assert provider.calls[0]["callback_token"] == "token"


@pytest.mark.asyncio
async def test_crash_after_claim_never_auto_resends_dispatch(monkeypatch):
    calls = []

    async def fake_call(fn, *args):
        calls.append(fn.__name__)
        if fn is scheduler._claim_payment_dispatch:
            return len([x for x in calls if x == "_claim_payment_dispatch"]) == 1
        raise AssertionError(f"unexpected transactional call: {fn.__name__}")

    async def crashed_intent(_intent_id):
        raise RuntimeError("worker crashed before provider call")

    monkeypatch.setattr(scheduler, "_call", fake_call)
    monkeypatch.setattr(scheduler, "_payment_intent_for_worker", crashed_intent)
    with pytest.raises(RuntimeError):
        await scheduler._dispatch_payment_intent("intent")

    # A second worker sees claim=false for dispatching and therefore cannot call
    # the provider again; reconciliation must mark it unknown first.
    assert await scheduler._dispatch_payment_intent("intent") is None
    assert calls.count("_claim_payment_dispatch") == 2


@pytest.mark.asyncio
async def test_crash_after_provider_call_never_auto_resends(monkeypatch):
    calls = []

    async def fake_call(fn, *args, **kwargs):
        calls.append((fn.__name__, args, kwargs))
        if fn is scheduler._claim_payment_dispatch:
            return len([x for x in calls if x[0] == "_claim_payment_dispatch"]) == 1
        if fn is scheduler._save_payment_dispatch:
            raise RuntimeError("crashed before result commit")
        raise AssertionError(fn.__name__)

    class Provider:
        async def stk_push(self, **kwargs):
            return {"response_code": "0", "checkout_request_id": "checkout"}

    monkeypatch.setattr(scheduler, "_call", fake_call)
    monkeypatch.setattr(scheduler, "_payment_intent_for_worker", lambda _id: _intent())
    monkeypatch.setattr(scheduler, "get_mpesa", lambda: Provider())
    with pytest.raises(RuntimeError):
        await scheduler._dispatch_payment_intent("intent")
    assert await scheduler._dispatch_payment_intent("intent") is None
    assert len([x for x in calls if x[0] == "_claim_payment_dispatch"]) == 2


async def _intent():
    return {
        "method": "mpesa_stk", "msisdn_e164": "+254712345678", "amount": "100.00",
        "reference": "LB-1", "callback_token": "token",
    }
