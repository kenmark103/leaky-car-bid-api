import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from app.main import app
from app.modules.bidding.router import BID_REJECTION_ERRORS, _rejection_response


DB_REASONS = {
    "auction_not_live", "lot_closed", "suspended", "not_eligible", "phone_not_verified",
    "terms_not_accepted", "already_leading", "price_changed", "below_increment",
    "deposit_full", "deposit_insufficient",
}
SERVICE_REMAPS = {"deposit_missing", "lot_withdrawn", "auction_paused"}


def _body(reason: str) -> dict:
    return {
        "accepted": False,
        "bid_id": 42,
        "reason_code": reason,
        "high_amount": Decimal("100000.00"),
        "close_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "minimum_next_bid": Decimal("105000.00"),
    }


def test_all_bid_reasons_have_the_decided_mapping_and_error_contract():
    assert set(BID_REJECTION_ERRORS) == DB_REASONS | SERVICE_REMAPS
    for reason, (status, _) in BID_REJECTION_ERRORS.items():
        response = _rejection_response(_body(reason))
        assert response.status_code == status
        payload = json.loads(response.body)
        assert set(payload) == {"error"}
        assert payload["error"]["code"] == reason
        assert payload["error"]["details"]["high_amount"] == "100000.00"
        if reason in {"below_increment", "price_changed"}:
            assert payload["error"]["details"]["min_next_bid"] == "105000.00"


def test_bid_db_reason_check_matches_the_reason_inventory():
    sql = Path(__file__).parents[1].joinpath("db", "LeakeyBid_schema.sql").read_text(encoding="utf-8")
    match = re.search(r"reject_reason\s+text CHECK \(reject_reason IN \(([^)]*)\)\)", sql)
    assert match
    assert set(re.findall(r"'([^']+)'", match.group(1))) == DB_REASONS


def test_bid_openapi_documents_typed_success_and_bid_error_examples():
    operation = app.openapi()["paths"]["/api/v1/me/lots/{lot_id}/bids"]["post"]
    assert operation["security"] == [{"BearerBidder": []}]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("BidResponse")
    for status in ("403", "409", "422"):
        response = operation["responses"][status]
        assert response["content"]["application/json"]["schema"]["$ref"].endswith("ErrorEnvelope")
        assert response["content"]["application/json"]["examples"]
        assert "HTTPValidationError" not in json.dumps(response)
