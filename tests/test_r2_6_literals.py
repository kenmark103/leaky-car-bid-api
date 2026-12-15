import re
from typing import get_args, get_origin, get_args
from pathlib import Path

from app.api_contracts import bidder


SQL = Path(__file__).parents[1].joinpath("db", "LeakeyBid_schema.sql").read_text(encoding="utf-8")


def _table(name: str) -> str:
    match = re.search(rf"CREATE TABLE lb\.{name} \((.*?)(?:\n\);)", SQL, re.S)
    assert match, name
    return match.group(1)


def _check_values(table: str, column: str) -> set[str]:
    block = _table(table)
    match = re.search(rf"\b{column}\s+[^,]+CHECK \({column} IN \(([^)]*)\)\)", block)
    assert match, f"no CHECK for {table}.{column}"
    return set(re.findall(r"'([^']+)'", match.group(1)))


def _literal_values(model, field: str) -> set[str]:
    schema = model.model_json_schema()
    prop = schema["properties"][field]

    def collect(node):
        values = set(node.get("enum", []))
        for child in node.get("anyOf", []):
            values |= collect(child)
        return values

    return collect(prop)


def test_migrated_literals_match_database_checks():
    cases = [
        (bidder.BidContext, "auction_status", "auctions", "status"),
        (bidder.BidContext, "lot_status", "lots", "status"),
        (bidder.BidResult, "status", "bids", "status"),
        (bidder.Deposit, "status", "deposits", "status"),
        (bidder.DepositHold, "state", "deposit_lot_holds", "state"),
        (bidder.PaymentIntent, "status", "payment_intents", "status"),
        (bidder.PaymentIntent, "method", "payment_intents", "method"),
        (bidder.PaymentIntent, "purpose", "payment_intents", "purpose"),
        (bidder.BankTransfer, "status", "bank_transfers", "status"),
        (bidder.Refund, "method", "refunds", "method"),
        (bidder.Refund, "status", "refunds", "status"),
        (bidder.Booking, "kind", "viewing_bookings", "kind"),
        (bidder.Booking, "status", "viewing_bookings", "status"),
        (bidder.Booking, "channel", "viewing_bookings", "channel"),
        (bidder.Notification, "channel", "notifications", "channel"),
        (bidder.Notification, "status", "notifications", "status"),
        (bidder.Document, "kind", "documents", "kind"),
        (bidder.Document, "visibility", "documents", "visibility"),
        (bidder.GatePass, "status", "gate_passes", "status"),
    ]
    for model, field, table, column in cases:
        assert _literal_values(model, field) == _check_values(table, column), (model.__name__, field)
