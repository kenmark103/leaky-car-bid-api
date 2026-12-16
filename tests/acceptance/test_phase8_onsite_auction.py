"""Task 08 acceptance checks for the 1A onsite/online boundary."""

from types import SimpleNamespace

import pytest

from app.core.errors import DomainError
from app.modules.auctions.schemas import AuctionCreate
from app.modules.bidding.service import _eligibility_reason
from app.modules.deposits import repo as deposits_repo
from app.modules.deposits import service as deposits_service

pytestmark = pytest.mark.acceptance


def test_phase8_new_auctions_default_to_onsite_and_allow_explicit_online_mode():
    common = {
        "name": "1A Showroom",
        "auction_date": "2026-12-20",
        "bidding_opens_at": "2026-12-20T08:00:00Z",
        "first_lot_closes_at": "2026-12-20T09:00:00Z",
        "lot_gap_seconds": 30,
        "lots_per_deposit": 1,
    }
    assert AuctionCreate(**common).mode == "onsite"
    assert AuctionCreate(**common, mode="online").mode == "online"


def test_phase8_onsite_auction_is_never_bid_eligible():
    allowed, reason = _eligibility_reason(
        {
            "auction_mode": "onsite",
            "auction_status": "live",
            "lot_status": "open",
        },
        "bidder-1",
    )
    assert allowed is False
    assert reason == "onsite_auction"


async def test_phase8_onsite_deposit_quote_is_refused(monkeypatch):
    async def fake_context(handle, lot_id):
        return {"auction_mode": "onsite"}

    monkeypatch.setattr(deposits_repo, "get_lot_context", fake_context)

    with pytest.raises(DomainError) as denied:
        await deposits_service.quote_for_lot(SimpleNamespace(conn=None), "11111111-1111-1111-1111-111111111111")
    assert denied.value.status_code == 409
    assert denied.value.code == "online_bidding_disabled"


async def test_phase8_onsite_deposit_creation_is_refused(monkeypatch):
    async def fake_context(handle, lot_id):
        return {"auction_mode": "onsite", "lot_status": "scheduled", "listing_discarded_at": None, "listing_status": "published"}

    monkeypatch.setattr(deposits_repo, "get_lot_context", fake_context)
    payload = SimpleNamespace(lot_id="11111111-1111-1111-1111-111111111111", method="bank", msisdn_e164=None)
    handle = SimpleNamespace(bidder={"id": "bidder-1"})

    with pytest.raises(DomainError) as denied:
        await deposits_service.create_deposit_for_lot(handle, payload, "phase8-key")
    assert denied.value.code == "online_bidding_disabled"
