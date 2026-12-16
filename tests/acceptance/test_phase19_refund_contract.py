"""Task 19 acceptance checks that do not require a live payment provider."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api_contracts.bidder import Refund
from app.modules.refunds import service

pytestmark = pytest.mark.acceptance


@pytest.mark.asyncio
async def test_refund_create_returns_the_complete_frontend_shape(monkeypatch):
    refund_id = str(uuid4())
    row = {
        "id": refund_id,
        "deposit_id": str(uuid4()),
        "amount": "100.00",
        "method": "mpesa_b2c",
        "destination_masked": "+2547123•••678",
        "status": "initiated",
        "initiated_at": None,
        "due_by": None,
        "completed_at": None,
    }
    monkeypatch.setattr("app.modules.refunds.repo.create", lambda *args: _return(refund_id))
    monkeypatch.setattr("app.modules.refunds.repo.get", lambda *args: _return(row))

    result = await service.create(SimpleNamespace(), SimpleNamespace(deposit_id=str(uuid4())), "key")
    validated = Refund.model_validate(result)
    assert str(validated.id) == refund_id
    assert validated.status == "initiated"
    assert result["destination_masked"] == "+2547123•••678"


@pytest.mark.asyncio
async def test_refund_create_fails_closed_if_readback_is_missing(monkeypatch):
    monkeypatch.setattr("app.modules.refunds.repo.create", lambda *args: _return(str(uuid4())))
    monkeypatch.setattr("app.modules.refunds.repo.get", lambda *args: _return(None))

    with pytest.raises(Exception) as exc:
        await service.create(SimpleNamespace(), SimpleNamespace(deposit_id=str(uuid4())), "key")
    assert getattr(exc.value, "code", None) == "refund_not_created"


async def _return(value):
    return value
