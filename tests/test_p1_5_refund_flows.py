import uuid
from decimal import Decimal

import httpx
import pytest

from app.main import app
from tests.utils import auth_header, owner_conn, register_bidder


async def _make_refundable_deposit(bidder_id: str) -> str:
    auction_id = uuid.uuid4()
    payment_id = uuid.uuid4()
    deposit_id = uuid.uuid4()
    ledger_tx_id = uuid.uuid4()
    conn = await owner_conn()
    try:
        await conn.execute("SET session_replication_role = replica")
        await conn.execute(
            "INSERT INTO lb.auctions (id, name, auction_date, status, bidding_opens_at, "
            "first_lot_closes_at, lot_gap_seconds, anti_snipe_window_s, anti_snipe_extension_s, "
            "lots_per_deposit, settings_version_id) "
            "VALUES ($1, 'P1.5.4 refund auction', current_date, 'closed', "
            "now() - interval '2 days', now() - interval '1 day', 60, 0, 0, 1, $2)",
            auction_id,
            uuid.uuid4(),
        )
        await conn.execute(
            "INSERT INTO lb.payments (id, bidder_id, method, amount, source_msisdn_e164, "
            "confirmed_at, ledger_transaction_id) "
            "VALUES ($1, $2, 'mpesa', $3, '+254712345678', now(), $4)",
            payment_id,
            uuid.UUID(bidder_id),
            Decimal("100.00"),
            ledger_tx_id,
        )
        await conn.execute(
            "INSERT INTO lb.deposits (id, bidder_id, auction_id, amount, lots_covered, method, "
            "status, cleared_at) "
            "VALUES ($1, $2, $3, $4, 1, 'mpesa', 'cleared', now())",
            deposit_id,
            uuid.UUID(bidder_id),
            auction_id,
            Decimal("100.00"),
        )
        await conn.execute(
            "INSERT INTO lb.fund_allocations (source_kind, payment_id, target_kind, "
            "target_deposit_id, amount, posting_key, ledger_transaction_id, allocated_at) "
            "VALUES ('payment', $1, 'deposit', $2, $3, $4, $5, now())",
            payment_id,
            deposit_id,
            Decimal("100.00"),
            f"p1.5.4-funding-{deposit_id}",
            ledger_tx_id,
        )
    finally:
        await conn.close()
    return str(deposit_id)


@pytest.mark.asyncio
async def test_post_me_refunds_first_call_and_replay_observed_statuses(client):
    bidder = await register_bidder(client, full_name="P1.5.4 Refund Bidder")
    deposit_id = await _make_refundable_deposit(bidder["bidder"]["id"])
    key = f"p1.5.4-refund-{uuid.uuid4()}"
    headers = {**auth_header(bidder["access_token"]), "Idempotency-Key": key}

    # Observed behaviour, intentionally left unchanged for P1.5.4: the route's
    # response_model=RefundResponse requires a status field while service.create
    # returns only {"id": ...}. FastAPI raises ResponseValidationError, yielding
    # 500 internal_error and rolling the transaction back on both calls.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as raw_client:
        first = await raw_client.post(
            "/api/v1/me/refunds", json={"deposit_id": deposit_id}, headers=headers
        )
        replay = await raw_client.post(
            "/api/v1/me/refunds", json={"deposit_id": deposit_id}, headers=headers
        )

    assert first.status_code == 500, first.text
    assert first.json()["error"]["code"] == "internal_error"
    assert replay.status_code == 500, replay.text
    assert replay.json()["error"]["code"] == "internal_error"

    conn = await owner_conn()
    try:
        refund_count = await conn.fetchval(
            "SELECT count(*) FROM lb.refunds WHERE idempotency_key = $1", key
        )
        deposit_status = await conn.fetchval(
            "SELECT status FROM lb.deposits WHERE id = $1", deposit_id
        )
    finally:
        await conn.close()
    assert refund_count == 0
    assert deposit_status == "cleared"


@pytest.mark.asyncio
async def test_admin_refund_get_payout_result_flow_end_to_end(client, staff_all_perms):
    bidder = await register_bidder(client, full_name="P1.5.4 Admin Refund Bidder")
    deposit_id = await _make_refundable_deposit(bidder["bidder"]["id"])

    conn = await owner_conn()
    try:
        refund_id = str(
            await conn.fetchval(
                "SELECT lb.create_refund($1::uuid, $2)",
                deposit_id,
                f"p1.5.4-admin-{uuid.uuid4()}",
            )
        )
    finally:
        await conn.close()

    fetched = await client.get(
        f"/api/v1/admin/refunds/{refund_id}", headers=staff_all_perms
    )
    assert fetched.status_code == 200, fetched.text
    refund = fetched.json()
    assert refund["id"] == refund_id
    assert refund["deposit_id"] == deposit_id
    assert refund["status"] == "initiated"
    assert refund["amount"] == "100.00"
    assert refund["completed_at"] is None

    payout_headers = {**staff_all_perms, "Idempotency-Key": f"p1.5.4-payout-{uuid.uuid4()}"}
    payout = await client.post(
        f"/api/v1/admin/refunds/{refund_id}/payout", headers=payout_headers
    )
    assert payout.status_code == 200, payout.text
    attempt_id = payout.json()["attempt_id"]

    after_payout = await client.get(
        f"/api/v1/admin/refunds/{refund_id}", headers=staff_all_perms
    )
    assert after_payout.status_code == 200, after_payout.text
    assert after_payout.json()["status"] == "sent"

    result = await client.post(
        f"/api/v1/admin/refund-attempts/{attempt_id}/result",
        json={"result": "success", "code": "0", "confirmed": True},
        headers=staff_all_perms,
    )
    assert result.status_code == 200, result.text
    assert result.json() == {"status": "recorded"}

    after_result = await client.get(
        f"/api/v1/admin/refunds/{refund_id}", headers=staff_all_perms
    )
    assert after_result.status_code == 200, after_result.text
    completed = after_result.json()
    assert completed["status"] == "completed"
    assert completed["completed_at"] is not None

    conn = await owner_conn()
    try:
        attempt = await conn.fetchrow(
            "SELECT result, result_code FROM lb.refund_attempts WHERE id = $1",
            attempt_id,
        )
        deposit_status = await conn.fetchval(
            "SELECT status FROM lb.deposits WHERE id = $1", deposit_id
        )
    finally:
        await conn.close()
    assert attempt["result"] == "success"
    assert attempt["result_code"] == "0"
    assert deposit_status == "refunded"
