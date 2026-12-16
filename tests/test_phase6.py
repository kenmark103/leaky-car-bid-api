import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta, timezone

from app.core.realtime import get_hub
from app.integrations.mpesa import callback_signature
from tests.test_phase3 import make_base, make_staff_with_role
from tests.test_phase4 import auction_payload, publish_listing
from tests.test_phase5 import callback_payload, start_deposit
from tests.utils import (
    admin_token,
    auth_header,
    owner_conn,
    register_bidder,
    response_data,
)

TERMS_ID = "33333333-3333-3333-3333-333333333331"


async def published_lot(client, admin_headers, reviewer_headers, label: str, opening: str = "100000.00"):
    manager = await make_staff_with_role(client, admin_headers, "auction_manager", label)
    opens = datetime.now(UTC) + timedelta(days=3)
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
        json={"listing_id": listing["id"], "lot_number": "L1", "opening_bid": opening},
        headers=manager["headers"],
    )
    assert lot.status_code == 201, lot.text
    lot_id = response_data(lot)["id"]
    published = await client.post(f"/api/v1/admin/auctions/{auction_id}/publish", headers=manager["headers"])
    assert published.status_code == 200, published.text
    return auction_id, lot_id


async def sql_live(auction_id: str, lot_id: str, *, close_in_seconds: int = 3600) -> None:
    conn = await owner_conn()
    try:
        await conn.execute(
            "UPDATE lb.auctions SET bidding_opens_at = now() - interval '1 minute' WHERE id = $1",
            uuid.UUID(auction_id),
        )
        await conn.execute(
            "UPDATE lb.lots SET scheduled_close_at = now() + make_interval(secs => $2), "
            "current_close_at = now() + make_interval(secs => $2) WHERE id = $1",
            uuid.UUID(lot_id),
            close_in_seconds,
        )
    finally:
        await conn.close()


async def sql_close(lot_id: str, seconds_from_now: int) -> None:
    conn = await owner_conn()
    try:
        await conn.execute(
            "UPDATE lb.lots SET current_close_at = now() + make_interval(secs => $2) WHERE id = $1",
            uuid.UUID(lot_id),
            seconds_from_now,
        )
    finally:
        await conn.close()


async def sql_rows(query: str, *args):
    conn = await owner_conn()
    try:
        return await conn.fetch(query, *args)
    finally:
        await conn.close()


async def open_auction(client, admin_headers, auction_id: str) -> dict:
    resp = await client.post(f"/api/v1/admin/auctions/{auction_id}/open", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    return response_data(resp)


async def ready_bidder(client, lot_id: str, name: str) -> tuple[dict, dict]:
    bidder = await register_bidder(client, full_name=name)
    headers = auth_header(bidder["access_token"])
    accepted = await client.post(f"/api/v1/me/terms/{TERMS_ID}/accept", headers=headers)
    assert accepted.status_code == 200, accepted.text

    created = await start_deposit(client, headers, lot_id, "mpesa", bidder["bidder"]["mobile_e164"], f"dep-{uuid.uuid4()}")
    raw = callback_payload(
        created["stk_push"]["checkout_request_id"],
        created["payment_intent"]["amount"],
        bidder["bidder"]["mobile_e164"],
        "QK" + uuid.uuid4().hex[:9].upper(),
    )
    callback = await client.post(
        "/api/v1/hooks/mpesa",
        content=raw,
        headers={"x-mpesa-signature": callback_signature(raw), "content-type": "application/json"},
    )
    assert callback.status_code == 200, callback.text
    detail = await client.get(f"/api/v1/me/deposits/{created['deposit']['id']}", headers=headers)
    assert response_data(detail)["status"] == "cleared", detail.text
    return bidder, headers


async def place_bid(client, headers, lot_id: str, amount: str, key: str | None = None) -> dict:
    resp = await client.post(
        f"/api/v1/me/lots/{lot_id}/bids",
        json={"amount": amount, "client_sent_at": datetime.now(UTC).isoformat()},
        headers={**headers, "Idempotency-Key": key or f"bid-{uuid.uuid4()}"},
    )
    if resp.status_code == 200:
        return response_data(resp)
    assert resp.status_code in {403, 409, 422}, resp.text
    error = response_data(resp)["error"]
    return {
        "accepted": False,
        "reason_code": error["code"],
        "bid_id": error["details"]["bid_id"],
        "high_amount": error["details"].get("high_amount"),
    }


async def test_concurrent_bids_have_one_winner_sequential_seq_and_idempotent_replay(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6race")

    bidder1, h1 = await ready_bidder(client, lot_id, "Race One")
    _, h2 = await ready_bidder(client, lot_id, "Race Two")

    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    # six requests at the same opening amount: only one can win
    key = f"race-{uuid.uuid4()}"
    results = await asyncio.gather(
        *[place_bid(client, h1 if i % 2 == 0 else h2, lot_id, "100000.00", key if i == 0 else None) for i in range(6)]
    )
    accepted = [r for r in results if r["accepted"]]
    assert len(accepted) == 1, results
    assert accepted[0]["seq_no"] == 1
    assert {r["reason_code"] for r in results if not r["accepted"]} <= {"price_changed", "already_leading"}

    # find which bidder won through /me/bids
    mine1 = response_data(await client.get("/api/v1/me/bids", headers=h1))["items"]
    mine2 = response_data(await client.get("/api/v1/me/bids", headers=h2))["items"]
    winner_headers = h1 if mine1 and mine1[0]["outcome"] == "leading" else h2
    loser_headers = h2 if winner_headers == h1 else h1
    assert (mine1 or mine2)[0]["outcome"] == "leading"

    # the same Idempotency-Key gets the first answer back, not a new bid
    replay_key = f"replay-{uuid.uuid4()}"
    first = await place_bid(client, loser_headers, lot_id, "105000.00", replay_key)
    assert first["accepted"] is True and first["seq_no"] == 2
    replay = await place_bid(client, loser_headers, lot_id, "105000.00", replay_key)
    assert replay["bid_id"] == first["bid_id"]
    assert replay["accepted"] is True and replay["seq_no"] == 2

    second = await place_bid(client, winner_headers, lot_id, "110000.00")
    assert second["accepted"] is True and second["seq_no"] == 3

    rows = await sql_rows(
        "SELECT seq_no, status FROM lb.bids WHERE lot_id = $1 AND status = 'accepted' ORDER BY seq_no",
        uuid.UUID(lot_id),
    )
    assert [int(r["seq_no"]) for r in rows] == [1, 2, 3]

    live = await client.get(f"/api/v1/public/lots/{lot_id}/live")
    assert live.status_code == 200, live.text
    state = response_data(live)
    assert state["lot"]["bid_count"] == 3
    assert state["lot"]["high_amount"] == "110000.00"
    assert state["lot"]["minimum_next_bid"] == "115000.00"

    # a bid inside the anti-snipe window moves the close later
    await sql_close(lot_id, 30)
    before = response_data(await client.get(f"/api/v1/public/lots/{lot_id}/live"))["lot"]["current_close_at"]
    late = await place_bid(client, loser_headers, lot_id, "115000.00")
    assert late["accepted"] is True
    assert late["close_at"] > before
    extended = response_data(await client.get(f"/api/v1/public/lots/{lot_id}/live"))
    assert extended["lot"]["extensions_count"] >= 1
    assert extended["lot"]["current_close_at"] > late["server_time"]


async def test_paused_auction_rejects_bids_and_resume_needs_an_approval(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6pause")
    _, bidder_headers = await ready_bidder(client, lot_id, "Paused Bidder")
    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    finance = await make_staff_with_role(client, admin_headers, "finance", "phase6fin")
    denied = await client.post(
        f"/api/v1/admin/auctions/{auction_id}/pause",
        json={"reason": "no permission"},
        headers=finance["headers"],
    )
    assert denied.status_code == 403

    paused = await client.post(
        f"/api/v1/admin/auctions/{auction_id}/pause",
        json={"reason": "power cut at the yard"},
        headers=admin_headers,
    )
    assert paused.status_code == 200, paused.text
    incident_id = response_data(paused)["incident"]["id"]
    assert response_data(paused)["incident"]["status"] == "open"
    assert response_data(paused)["auction"]["auction"]["status"] == "paused"

    rejected = await place_bid(client, bidder_headers, lot_id, "120000.00")
    assert rejected["accepted"] is False
    assert rejected["reason_code"] == "auction_paused"

    approval = await client.post(
        "/api/v1/admin/approvals",
        json={
            "type": "resume_lots",
            "subject_type": "incident",
            "subject_id": incident_id,
            "reason": "power is back",
        },
        headers=admin_headers,
    )
    assert approval.status_code == 201, approval.text
    approval_id = response_data(approval)["id"]

    self_approve = await client.post(f"/api/v1/admin/approvals/{approval_id}/approve", json={}, headers=admin_headers)
    assert self_approve.status_code == 403

    supervisor = await make_staff_with_role(client, admin_headers, "supervisor", "phase6sup")
    approved = await client.post(
        f"/api/v1/admin/approvals/{approval_id}/approve",
        json={"note": "checked the yard"},
        headers=supervisor["headers"],
    )
    assert approved.status_code == 200, approved.text

    resumed = await client.post(
        f"/api/v1/admin/incidents/{incident_id}/resume",
        json={"approval_id": approval_id},
        headers=admin_headers,
    )
    assert resumed.status_code == 200, resumed.text
    assert response_data(resumed)["auction"]["auction"]["status"] == "live"
    assert response_data(resumed)["incident"]["status"] == "resolved"

    accepted = await place_bid(client, bidder_headers, lot_id, "120000.00")
    assert accepted["accepted"] is True


async def test_eligibility_reasons_and_no_deposit_rejection(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6elig")
    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    bidder = await register_bidder(client, full_name="Eligibility Bidder")
    headers = auth_header(bidder["access_token"])

    no_terms = await client.get(f"/api/v1/me/lots/{lot_id}/eligibility", headers=headers)
    assert no_terms.status_code == 200, no_terms.text
    assert response_data(no_terms)["can_bid"] is False
    assert response_data(no_terms)["reason"] == "terms_not_accepted"

    assert (await client.post(f"/api/v1/me/terms/{TERMS_ID}/accept", headers=headers)).status_code == 200
    no_deposit = await client.get(f"/api/v1/me/lots/{lot_id}/eligibility", headers=headers)
    assert response_data(no_deposit)["reason"] == "deposit_missing"

    rejected_key = f"rejected-{uuid.uuid4()}"
    rejected_response = await client.post(
        f"/api/v1/me/lots/{lot_id}/bids",
        json={"amount": "100000.00"},
        headers={**headers, "Idempotency-Key": rejected_key},
    )
    assert rejected_response.status_code == 403
    assert response_data(rejected_response)["error"]["code"] == "deposit_missing"
    rejected_body = response_data(rejected_response)
    rejected_id = rejected_body["error"]["details"]["bid_id"]
    replay = await client.post(
        f"/api/v1/me/lots/{lot_id}/bids",
        json={"amount": "100000.00"},
        headers={**headers, "Idempotency-Key": rejected_key},
    )
    assert replay.status_code == rejected_response.status_code
    assert response_data(replay) == rejected_body
    rows = await sql_rows("SELECT status, reject_reason FROM lb.bids WHERE id = $1", rejected_id)
    assert len(rows) == 1 and rows[0]["status"] == "rejected" and rows[0]["reject_reason"] == "not_eligible"

    suspend = await client.post(
        f"/api/v1/admin/bidders/{bidder['bidder']['id']}/suspend",
        json={"reason": "test suspension"},
        headers=admin_headers,
    )
    assert suspend.status_code == 200, suspend.text
    blocked = await client.get(f"/api/v1/me/lots/{lot_id}/eligibility", headers=headers)
    assert blocked.status_code == 403
    assert response_data(blocked)["error"]["code"] == "bidder_suspended"


async def test_below_reserve_decision_accept_and_bidder_outcome(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6reserve")
    _, bidder_headers = await ready_bidder(client, lot_id, "Reserve Bidder")
    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    # listing reserve is 300,000; this bid is below it
    bid = await place_bid(client, bidder_headers, lot_id, "200000.00")
    assert bid["accepted"] is True
    await sql_close(lot_id, -1)
    closed = await client.post(f"/api/v1/admin/lots/{lot_id}/close", headers=admin_headers)
    assert closed.status_code == 200, closed.text
    assert response_data(closed)["sale_id"] is None
    assert response_data(closed)["lot"]["result"] == "below_reserve"

    pending = await client.get(f"/api/v1/admin/lots/{lot_id}/reserve-decision", headers=admin_headers)
    assert pending.status_code == 200, pending.text
    assert response_data(pending)["decision"] == "pending"

    mine = response_data(await client.get("/api/v1/me/bids", headers=bidder_headers))["items"]
    assert mine[0]["outcome"] == "reserve_pending"

    decided = await client.post(
        f"/api/v1/admin/lots/{lot_id}/reserve-decision",
        json={"accept": True, "consignor_contact": "Jane at the consignor"},
        headers=admin_headers,
    )
    assert decided.status_code == 200, decided.text
    assert response_data(decided)["sale_id"]
    assert response_data(decided)["decision"]["decision"] == "accepted"
    assert response_data(decided)["lot"]["lot"]["result"] == "sold"

    won = response_data(await client.get("/api/v1/me/bids", headers=bidder_headers))["items"]
    assert won[0]["outcome"] == "won"
    assert won[0]["sale_status"] == "awaiting_first"


async def test_below_reserve_decline_marks_the_bidder_lost(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6decline")
    _, bidder_headers = await ready_bidder(client, lot_id, "Decline Bidder")
    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    assert (await place_bid(client, bidder_headers, lot_id, "200000.00"))["accepted"] is True
    await sql_close(lot_id, -1)
    closed = await client.post(f"/api/v1/admin/lots/{lot_id}/close", headers=admin_headers)
    assert closed.status_code == 200, closed.text

    decided = await client.post(
        f"/api/v1/admin/lots/{lot_id}/reserve-decision",
        json={"accept": False, "consignor_contact": "Consignor declined by phone"},
        headers=admin_headers,
    )
    assert decided.status_code == 200, decided.text
    assert response_data(decided)["sale_id"] is None
    assert response_data(decided)["decision"]["decision"] == "declined"

    lost = response_data(await client.get("/api/v1/me/bids", headers=bidder_headers))["items"]
    assert lost[0]["outcome"] == "lost"


async def test_worker_closes_lots_and_finishes_the_auction(client):
    from app.workers.scheduler import run_once

    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6worker")
    _, bidder_headers = await ready_bidder(client, lot_id, "Worker Bidder")
    await sql_live(auction_id, lot_id)

    opened = await run_once()
    assert auction_id in opened["opened"]
    live = response_data(await client.get(f"/api/v1/public/auctions/{auction_id}/live"))
    assert live["auction"]["status"] == "live"

    bid = await place_bid(client, bidder_headers, lot_id, "300000.00")
    assert bid["accepted"] is True

    await sql_close(lot_id, -1)
    closed = await run_once()
    row = next((item for item in closed["closed"] if item["lot_id"] == lot_id), None)
    assert row is not None and row["sale_id"]
    assert auction_id in closed["finished"]

    finished = response_data(await client.get(f"/api/v1/public/auctions/{auction_id}/live"))
    assert finished["auction"]["status"] == "closed"
    assert finished["auction"]["lots"][0]["result"] == "sold"

    again = await run_once()
    assert not any(item["lot_id"] == lot_id for item in again["closed"])


async def test_sse_snapshot_streams_and_hub_fan_out(client):
    admin_headers = auth_header(await admin_token(client))
    reviewer = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    auction_id, lot_id = await published_lot(client, admin_headers, reviewer, "phase6sse")
    bidder, bidder_headers = await ready_bidder(client, lot_id, "SSE Bidder")
    await sql_live(auction_id, lot_id)
    await open_auction(client, admin_headers, auction_id)

    hub = get_hub()
    queue = hub.subscribe(f"lot:{lot_id}")
    try:
        await hub.publish(f"lot:{lot_id}", {"table": "bids", "action": "INSERT", "lot_id": lot_id})
        event = await asyncio.wait_for(queue.get(), timeout=2)
        assert event["table"] == "bids" and event["seq"] > 0
    finally:
        hub.unsubscribe(f"lot:{lot_id}", queue)

    async with client.stream("GET", f"/api/v1/public/lots/{lot_id}/stream") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = response.aiter_lines()
        assert (await asyncio.wait_for(anext(lines), timeout=3)).startswith("id: ")
        assert await asyncio.wait_for(anext(lines), timeout=3) == "event: snapshot"
        data = await asyncio.wait_for(anext(lines), timeout=3)
        payload = json.loads(data.removeprefix("data: "))
        assert payload["type"] == "lot"
        assert payload["lot"]["id"] == lot_id

    async with client.stream(
        "GET",
        "/api/v1/me/stream",
        params={"token": bidder["access_token"]},
        headers={"Last-Event-ID": "0"},
    ) as response:
        assert response.status_code == 200
        lines = response.aiter_lines()
        assert (await asyncio.wait_for(anext(lines), timeout=3)).startswith("id: ")
        assert await asyncio.wait_for(anext(lines), timeout=3) == "event: snapshot"
        data = await asyncio.wait_for(anext(lines), timeout=3)
        assert json.loads(data.removeprefix("data: "))["type"] == "my_bids"

    bad_token = await client.get("/api/v1/me/stream", params={"token": "not-a-token"})
    assert bad_token.status_code == 401

    missing = await client.get(f"/api/v1/public/lots/{uuid.uuid4()}/stream")
    assert missing.status_code == 404
