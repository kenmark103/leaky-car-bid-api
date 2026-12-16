import json
import uuid
from datetime import datetime, timedelta, timezone

from app.integrations.mpesa import callback_signature
from tests.test_phase3 import make_base, make_staff_with_role
from tests.test_phase4 import auction_payload, publish_listing
from tests.utils import admin_token, auth_header, register_bidder, response_data


async def auction_with_lot(client, admin_headers, reviewer_headers, label: str) -> tuple[str, str]:
    manager = await make_staff_with_role(client, admin_headers, "auction_manager", label)
    opens = datetime.now(timezone.utc) + timedelta(days=3)
    created = await client.post(
        "/api/v1/admin/auctions",
        json=auction_payload(f"Auction {label}", opens=opens),
        headers=manager["headers"],
    )
    assert created.status_code == 201, created.text
    auction_id = response_data(created)["id"]

    base = await make_base(client, admin_headers, with_listing=True)
    listing = await publish_listing(client, admin_headers, reviewer_headers, base)
    lot = await client.post(
        f"/api/v1/admin/auctions/{auction_id}/lots",
        json={"listing_id": listing["id"], "lot_number": "L1", "opening_bid": "100000.00"},
        headers=manager["headers"],
    )
    assert lot.status_code == 201, lot.text
    lot_id = response_data(lot)["id"]

    published = await client.post(f"/api/v1/admin/auctions/{auction_id}/publish", headers=manager["headers"])
    assert published.status_code == 200, published.text
    return auction_id, lot_id


async def start_deposit(client, headers, lot_id: str, method: str, mobile: str, key: str) -> dict:
    body = {"lot_id": lot_id, "method": method}
    if method == "mpesa":
        body["msisdn_e164"] = mobile
    resp = await client.post("/api/v1/me/deposits", json=body, headers={**headers, "Idempotency-Key": key})
    assert resp.status_code == 201, resp.text
    return response_data(resp)


def callback_payload(checkout: str, amount: str, mobile: str, receipt: str) -> bytes:
    return json.dumps(
        {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": checkout,
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": float(amount)},
                            {"Name": "MpesaReceiptNumber", "Value": receipt},
                            {"Name": "PhoneNumber", "Value": mobile.replace("+", "")},
                        ]
                    },
                }
            }
        }
    ).encode()


async def test_mpesa_deposit_callback_is_idempotent(client):
    admin_headers = auth_header(await admin_token(client))
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    _, lot_id = await auction_with_lot(client, admin_headers, admin2_headers, "phase5mpesa")

    bidder = await register_bidder(client, full_name="Deposit Bidder")
    headers = auth_header(bidder["access_token"])

    quote = await client.get(f"/api/v1/public/lots/{lot_id}/deposit-quote", headers=headers)
    assert quote.status_code == 200, quote.text
    amount = response_data(quote)["deposit_amount"]

    key = f"dep-{uuid.uuid4()}"
    created = await start_deposit(client, headers, lot_id, "mpesa", bidder["bidder"]["mobile_e164"], key)
    deposit_id = created["deposit"]["id"]
    intent_id = created["payment_intent"]["id"]
    checkout = created["stk_push"]["checkout_request_id"]
    assert created["deposit"]["status"] == "pending"
    assert created["payment_intent"]["reference"].startswith("LB-")

    replay = await client.post(
        "/api/v1/me/deposits",
        json={"lot_id": lot_id, "method": "mpesa", "msisdn_e164": bidder["bidder"]["mobile_e164"]},
        headers={**headers, "Idempotency-Key": key},
    )
    assert replay.status_code == 200, replay.text
    replay_body = response_data(replay)
    assert replay_body["replayed"] is True
    assert replay_body["deposit"]["id"] == deposit_id
    assert replay_body["payment_intent"]["id"] == intent_id

    raw = callback_payload(checkout, amount, bidder["bidder"]["mobile_e164"], "QK123456789")
    callback = await client.post(
        "/api/v1/hooks/mpesa",
        content=raw,
        headers={"x-mpesa-signature": callback_signature(raw), "content-type": "application/json"},
    )
    assert callback.status_code == 200, callback.text
    assert response_data(callback)["payment_id"]

    after = await client.get(f"/api/v1/me/deposits/{deposit_id}", headers=headers)
    assert after.status_code == 200, after.text
    detail = response_data(after)
    assert detail["status"] == "cleared"
    assert float(detail["funded"]) == float(amount)
    assert len(detail["payments"]) == 1

    # the same callback again does not credit the deposit twice
    duplicate = await client.post(
        "/api/v1/hooks/mpesa",
        content=raw,
        headers={"x-mpesa-signature": callback_signature(raw), "content-type": "application/json"},
    )
    assert duplicate.status_code == 200, duplicate.text
    again = await client.get(f"/api/v1/me/deposits/{deposit_id}", headers=headers)
    assert float(response_data(again)["funded"]) == float(amount)
    assert len(response_data(again)["payments"]) == 1


async def test_bank_claim_stays_pending_until_approved_and_confirmed(client):
    admin_headers = auth_header(await admin_token(client))
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    finance = await make_staff_with_role(client, admin_headers, "finance", "phase5fin")
    _, lot_id = await auction_with_lot(client, admin_headers, admin2_headers, "phase5bank")

    bidder = await register_bidder(client, full_name="Bank Bidder")
    headers = auth_header(bidder["access_token"])

    created = await start_deposit(client, headers, lot_id, "bank", bidder["bidder"]["mobile_e164"], f"bank-{uuid.uuid4()}")
    deposit_id = created["deposit"]["id"]
    intent_id = created["payment_intent"]["id"]
    reference = created["payment_intent"]["reference"]
    amount = created["payment_intent"]["amount"]
    assert created["deposit"]["status"] == "awaiting_finance"

    claim_key = f"claim-{uuid.uuid4()}"
    claim = await client.post(
        "/api/v1/me/payments/bank-transfers",
        json={
            "payment_intent_id": intent_id,
            "amount": amount,
            "reference_quoted": reference,
            "payer_name": "Bank Bidder",
            "payer_account_masked": "****1234",
        },
        headers={**headers, "Idempotency-Key": claim_key},
    )
    assert claim.status_code == 201, claim.text
    transfer_id = response_data(claim)["bank_transfer"]["id"]
    assert response_data(claim)["bank_transfer"]["status"] == "reported"

    replayed_claim = await client.post(
        "/api/v1/me/payments/bank-transfers",
        json={"payment_intent_id": intent_id, "amount": amount},
        headers={**headers, "Idempotency-Key": claim_key},
    )
    assert replayed_claim.status_code == 200, replayed_claim.text
    assert response_data(replayed_claim)["bank_transfer"]["id"] == transfer_id

    pending = await client.get(f"/api/v1/me/deposits/{deposit_id}", headers=headers)
    assert response_data(pending)["status"] == "awaiting_finance"
    assert float(response_data(pending)["funded"]) == 0

    # a statement line is imported, matched, approved by finance and only then confirmed
    csv_data = (
        "value_date,amount,reference,narrative\n"
        f"{(datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()},{amount},{reference},Deposit transfer\n"
    ).encode()
    imported = await client.post(
        "/api/v1/admin/statement-lines/import",
        files={"file": ("statement.csv", csv_data, "text/csv")},
        data={"account_last4": "1234"},
        headers=admin_headers,
    )
    assert imported.status_code == 201, imported.text
    line_id = response_data(imported)["items"][0]["id"]

    matched = await client.post(
        f"/api/v1/admin/bank-transfers/{transfer_id}/match",
        json={"statement_line_id": line_id},
        headers={**admin_headers, "Idempotency-Key": f"match-{uuid.uuid4()}"},
    )
    assert matched.status_code == 200, matched.text
    approval = response_data(matched)["approval_request"]
    assert approval and approval["status"] == "pending"

    still = await client.get(f"/api/v1/me/deposits/{deposit_id}", headers=headers)
    assert response_data(still)["status"] == "awaiting_finance"
    assert float(response_data(still)["funded"]) == 0

    approved = await client.post(
        f"/api/v1/admin/approvals/{approval['id']}/approve",
        json={"note": "statement checked"},
        headers=finance["headers"],
    )
    assert approved.status_code == 200, approved.text

    confirmed = await client.post(
        f"/api/v1/admin/bank-transfers/{transfer_id}/confirm",
        json={"approval_id": approval["id"]},
        headers={**admin_headers, "Idempotency-Key": f"confirm-{uuid.uuid4()}"},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert response_data(confirmed)["payment"]["id"]

    cleared = await client.get(f"/api/v1/me/deposits/{deposit_id}", headers=headers)
    assert response_data(cleared)["status"] == "cleared"
    assert float(response_data(cleared)["funded"]) == float(amount)

    # another bidder can neither read this intent nor its payment
    other = await register_bidder(client, full_name="Other Bidder")
    other_headers = auth_header(other["access_token"])
    assert (await client.get(f"/api/v1/me/payment-intents/{intent_id}", headers=other_headers)).status_code == 404
    payment_id = response_data(confirmed)["payment"]["id"]
    assert (await client.get(f"/api/v1/me/payments/{payment_id}", headers=other_headers)).status_code == 404
    assert response_data(await client.get("/api/v1/me/payments", headers=other_headers))["items"] == []


async def test_deposit_writes_require_idempotency_key(client):
    admin_headers = auth_header(await admin_token(client))
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    _, lot_id = await auction_with_lot(client, admin_headers, admin2_headers, "phase5key")
    bidder = await register_bidder(client, full_name="Key Bidder")
    headers = auth_header(bidder["access_token"])

    missing = await client.post(
        "/api/v1/me/deposits",
        json={"lot_id": lot_id, "method": "mpesa", "msisdn_e164": bidder["bidder"]["mobile_e164"]},
        headers=headers,
    )
    assert missing.status_code == 400, missing.text
    assert response_data(missing)["error"]["code"] == "idempotency_key_required"
