import uuid
from datetime import UTC, datetime, timedelta, timezone

from tests.test_phase3 import (
    REQUIRED_SHOTS,
    make_base,
    make_staff_with_role,
    upload_photo,
)
from tests.utils import admin_token, auth_header, register_bidder, response_data


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def auction_payload(name: str, *, opens: datetime | None = None, gap: int = 120, **extra) -> dict:
    opens = opens or (datetime.now(UTC) + timedelta(days=5))
    first = opens + timedelta(hours=2)
    data = {
        "name": name,
        "auction_date": opens.date().isoformat(),
        "bidding_opens_at": opens.isoformat(),
        "first_lot_closes_at": first.isoformat(),
        "lot_gap_seconds": gap,
        "anti_snipe_window_s": 60,
        "anti_snipe_extension_s": 60,
        "lots_per_deposit": 2,
        "description_public": "Public auction description",
    }
    data.update(extra)
    return data


async def publish_listing(client, headers, reviewer_headers, base: dict) -> dict:
    listing_id = base["listing"]["id"]
    for shot in REQUIRED_SHOTS:
        uploaded = await upload_photo(client, headers, listing_id, shot)
        assert uploaded.status_code == 201, uploaded.text
    submitted = await client.post(f"/api/v1/admin/listings/{listing_id}/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    reviewed = await client.post(
        f"/api/v1/admin/listings/{listing_id}/review",
        json={"outcome": "approved", "note": "ok"},
        headers=reviewer_headers,
    )
    assert reviewed.status_code == 200, reviewed.text
    published = await client.post(f"/api/v1/admin/listings/{listing_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    return response_data(published)


async def create_yard(client, headers) -> str:
    suffix = uuid.uuid4().hex[:8]
    resp = await client.post(
        "/api/v1/admin/yards",
        json={"code": f"yd{suffix}", "name": f"Yard {suffix}", "address": "Industrial Area", "phone": "+254700111222"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return response_data(resp)["id"]


async def test_auction_lifecycle_lots_changes_and_permissions(client):
    admin_headers = auth_header(await admin_token(client))
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    manager1 = await make_staff_with_role(client, admin_headers, "auction_manager", "mgrone")
    manager2 = await make_staff_with_role(client, admin_headers, "auction_manager", "mgrtwo")
    h1, h2 = manager1["headers"], manager2["headers"]

    # non-manager (admin lacks auctions.manage) cannot create an auction
    denied = await client.post("/api/v1/admin/auctions", json=auction_payload("Denied"), headers=admin_headers)
    assert denied.status_code == 403, denied.text

    # schedule validation: closes before opens
    opens = datetime.now(UTC) + timedelta(days=5)
    bad = auction_payload("Bad schedule", opens=opens)
    bad["first_lot_closes_at"] = (opens - timedelta(minutes=5)).isoformat()
    invalid = await client.post("/api/v1/admin/auctions", json=bad, headers=h1)
    assert invalid.status_code == 422, invalid.text
    assert response_data(invalid)["error"]["code"] == "validation_failed"

    created = await client.post("/api/v1/admin/auctions", json=auction_payload("Main auction", opens=opens), headers=h1)
    assert created.status_code == 201, created.text
    auction = response_data(created)
    aid = auction["id"]
    assert auction["status"] == "draft" and auction["settings_version_id"]
    assert auction["row_version"] == 1

    # stale edit
    stale = await client.patch(
        f"/api/v1/admin/auctions/{aid}", json={"name": "Stale", "row_version": 99}, headers=h1
    )
    assert stale.status_code == 409 and response_data(stale)["error"]["code"] == "stale_version"
    edited = await client.patch(
        f"/api/v1/admin/auctions/{aid}", json={"name": "Main auction edited", "row_version": 1}, headers=h1
    )
    assert edited.status_code == 200, edited.text
    assert response_data(edited)["row_version"] == 2

    # assign yards
    yard1 = await create_yard(client, admin_headers)
    yard2 = await create_yard(client, admin_headers)
    bad_yard = await client.put(f"/api/v1/admin/auctions/{aid}/yards", json={"yard_ids": ["nope"]}, headers=h1)
    assert bad_yard.status_code == 422, bad_yard.text
    assigned = await client.put(
        f"/api/v1/admin/auctions/{aid}/yards", json={"yard_ids": [yard1, yard2, yard1]}, headers=h1
    )
    assert assigned.status_code == 200, assigned.text
    assert {y["id"] for y in response_data(assigned)["yards"]} == {yard1, yard2}

    # two published listings
    base1 = await make_base(client, admin_headers, with_listing=True)
    base2 = await make_base(client, admin_headers, with_listing=True)
    listing1 = await publish_listing(client, admin_headers, admin2_headers, base1)
    listing2 = await publish_listing(client, admin_headers, admin2_headers, base2)
    l1, l2 = listing1["id"], listing2["id"]

    # publish without lots is refused
    early = await client.post(f"/api/v1/admin/auctions/{aid}/publish", headers=h1)
    assert early.status_code == 409 and response_data(early)["error"]["code"] == "invalid_state"

    # add lot with default sequence/close time
    lot1_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": l1, "lot_number": "L1", "opening_bid": "400000.00"},
        headers=h1,
    )
    assert lot1_resp.status_code == 201, lot1_resp.text
    lot1 = response_data(lot1_resp)
    assert lot1["sequence"] == 1
    assert dt(lot1["scheduled_close_at"]) == dt(auction["first_lot_closes_at"])
    refreshed = await client.get(f"/api/v1/admin/listings/{l1}", headers=admin_headers)
    assert response_data(refreshed)["status"] == "in_auction"
    assert any(e["to_status"] == "in_auction" for e in response_data(refreshed)["status_events"])

    # same listing cannot be added twice while active
    dup_listing = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": l1, "lot_number": "L1B", "opening_bid": "410000.00"},
        headers=h1,
    )
    assert dup_listing.status_code == 409 and response_data(dup_listing)["error"]["code"] == "invalid_state"

    # duplicate lot number (case-insensitive) and duplicate sequence
    dup_number = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": l2, "lot_number": "l1", "opening_bid": "500000.00"},
        headers=h1,
    )
    assert dup_number.status_code == 409, dup_number.text
    dup_seq = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": l2, "lot_number": "L2", "sequence": 1, "opening_bid": "500000.00"},
        headers=h1,
    )
    assert dup_seq.status_code == 409, dup_seq.text
    lot2_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": l2, "lot_number": "L2", "sequence": 2, "opening_bid": "500000.00"},
        headers=h1,
    )
    assert lot2_resp.status_code == 201, lot2_resp.text
    lot2 = response_data(lot2_resp)
    assert dt(lot2["scheduled_close_at"]) == dt(auction["first_lot_closes_at"]) + timedelta(seconds=120)

    # edit lot: stale version, success, duplicate number
    stale_lot = await client.patch(
        f"/api/v1/admin/lots/{lot1['id']}",
        json={"opening_bid": "420000.00", "row_version": 99},
        headers=h1,
    )
    assert stale_lot.status_code == 409 and response_data(stale_lot)["error"]["code"] == "stale_version"
    updated_lot = await client.patch(
        f"/api/v1/admin/lots/{lot1['id']}",
        json={"lot_number": "L1A", "opening_bid": "420000.00", "row_version": 1},
        headers=h1,
    )
    assert updated_lot.status_code == 200, updated_lot.text
    body = response_data(updated_lot)
    assert body["lot_number"] == "L1A" and body["opening_bid"] == "420000.00"
    assert body["row_version"] == 2
    dup_patch = await client.patch(
        f"/api/v1/admin/lots/{lot1['id']}",
        json={"lot_number": "L2", "row_version": 2},
        headers=h1,
    )
    assert dup_patch.status_code == 409, dup_patch.text

    # reorder recalcs sequences and close times
    reordered = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots/reorder",
        json={"lot_ids": [lot2["id"], lot1["id"]]},
        headers=h1,
    )
    assert reordered.status_code == 200, reordered.text
    items = response_data(reordered)["items"]
    assert [item["id"] for item in items] == [lot2["id"], lot1["id"]]
    assert [item["sequence"] for item in items] == [1, 2]
    assert dt(items[0]["current_close_at"]) == dt(auction["first_lot_closes_at"])
    assert dt(items[1]["current_close_at"]) == dt(auction["first_lot_closes_at"]) + timedelta(seconds=120)
    bad_reorder = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots/reorder",
        json={"lot_ids": [lot1["id"]]},
        headers=h1,
    )
    assert bad_reorder.status_code == 409, bad_reorder.text

    # publish freezes settings version and deposit tiers
    published = await client.post(f"/api/v1/admin/auctions/{aid}/publish", headers=h1)
    assert published.status_code == 200, published.text
    pub = response_data(published)
    assert pub["status"] == "published" and pub["published_at"] is not None
    assert pub["settings_version_id"] == auction["settings_version_id"]
    listing1_detail = await client.get(f"/api/v1/admin/listings/{l1}", headers=admin_headers)
    assert response_data(listing1_detail)["deposit_tier_id"] is not None
    lots_resp = await client.get(f"/api/v1/admin/auctions/{aid}/lots", headers=h1)
    assert len(response_data(lots_resp)["items"]) == 2
    single_lot = await client.get(f"/api/v1/admin/lots/{lot1['id']}", headers=h1)
    assert single_lot.status_code == 200 and response_data(single_lot)["id"] == lot1["id"]

    # withdraw lot 2 with reason; listing reverts to published
    blank = await client.post(f"/api/v1/admin/lots/{lot2['id']}/withdraw", json={"reason": "   "}, headers=h1)
    assert blank.status_code == 422, blank.text
    withdrawn = await client.post(
        f"/api/v1/admin/lots/{lot2['id']}/withdraw", json={"reason": "Consignor withdrew"}, headers=h1
    )
    assert withdrawn.status_code == 200, withdrawn.text
    wbody = response_data(withdrawn)
    assert wbody["status"] == "withdrawn" and wbody["result"] == "withdrawn" and wbody["withdrawn_at"] is not None
    listing2_detail = await client.get(f"/api/v1/admin/listings/{l2}", headers=admin_headers)
    assert response_data(listing2_detail)["status"] == "published"
    public_withdrawn = await client.get(f"/api/v1/public/lots/{lot2['id']}")
    assert public_withdrawn.status_code == 404
    again = await client.post(f"/api/v1/admin/lots/{lot2['id']}/withdraw", json={"reason": "Again"}, headers=h1)
    assert again.status_code == 409, again.text

    # reschedule change: second-person approval, bound values, self-approval refused
    new_date = (opens.date() + timedelta(days=1)).isoformat()
    new_open = (opens + timedelta(minutes=30)).isoformat()
    change_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes",
        json={"kind": "reschedule", "new_auction_date": new_date, "new_bidding_opens_at": new_open, "reason": "Venue clash"},
        headers=h1,
    )
    assert change_resp.status_code == 201, change_resp.text
    change_body = response_data(change_resp)
    change_id = change_body["auction_change"]["id"]
    approval_id = change_body["approval_request"]["id"]
    assert change_body["auction_change"]["status"] == "pending"
    assert change_body["approval_request"]["status"] == "pending"
    bound = change_body["approval_request"]["payload_after"]
    assert bound["new_auction_date"] == new_date
    assert bound["kind"] == "reschedule" and bound["auction_id"] == aid

    self_approve = await client.post(
        f"/api/v1/admin/approvals/{approval_id}/approve", json={"note": "self"}, headers=h1
    )
    assert self_approve.status_code == 403 and response_data(self_approve)["error"]["code"] == "self_approval_forbidden"
    approved = await client.post(
        f"/api/v1/admin/approvals/{approval_id}/approve", json={"note": "fine"}, headers=h2
    )
    assert approved.status_code == 200, approved.text
    assert response_data(approved)["status"] == "approved"
    applied = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes/{change_id}/apply", json={"approval_id": approval_id}, headers=h1
    )
    assert applied.status_code == 200, applied.text
    assert response_data(applied)["auction_date"] == new_date
    assert dt(response_data(applied)["bidding_opens_at"]) == dt(new_open)
    reapply = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes/{change_id}/apply", json={"approval_id": approval_id}, headers=h1
    )
    assert reapply.status_code == 409, reapply.text

    # second change rejects reusing the consumed approval, then can be rejected
    second_change = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes",
        json={"kind": "reschedule", "new_auction_date": new_date, "new_viewing_from": (opens + timedelta(days=2)).date().isoformat(), "new_viewing_to": (opens + timedelta(days=3)).date().isoformat(), "reason": "Viewing change"},
        headers=h1,
    )
    assert second_change.status_code == 201, second_change.text
    second_id = response_data(second_change)["auction_change"]["id"]
    reused = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes/{second_id}/apply", json={"approval_id": approval_id}, headers=h1
    )
    assert reused.status_code == 409, reused.text
    rejected = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes/{second_id}/reject", json={"note": "Not needed"}, headers=h1
    )
    assert rejected.status_code == 200, rejected.text
    assert response_data(rejected)["status"] == "rejected"

    # cancellation change applies after approval
    cancel_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes",
        json={"kind": "cancel", "reason": "Auction cancelled"},
        headers=h1,
    )
    assert cancel_resp.status_code == 201, cancel_resp.text
    cancel_change_id = response_data(cancel_resp)["auction_change"]["id"]
    cancel_approval_id = response_data(cancel_resp)["approval_request"]["id"]
    approved_cancel = await client.post(
        f"/api/v1/admin/approvals/{cancel_approval_id}/approve", json={"note": "cancel ok"}, headers=h2
    )
    assert approved_cancel.status_code == 200, approved_cancel.text
    cancelled = await client.post(
        f"/api/v1/admin/auctions/{aid}/changes/{cancel_change_id}/apply",
        json={"approval_id": cancel_approval_id},
        headers=h1,
    )
    assert cancelled.status_code == 200, cancelled.text
    assert response_data(cancelled)["status"] == "cancelled" and response_data(cancelled)["cancelled_at"] is not None
    lot1_after = await client.get(f"/api/v1/admin/lots/{lot1['id']}", headers=h1)
    assert response_data(lot1_after)["status"] == "cancelled"
    listing1_after = await client.get(f"/api/v1/admin/listings/{l1}", headers=admin_headers)
    assert response_data(listing1_after)["status"] == "published"


async def test_public_search_watchlist_and_visibility(client):
    admin_headers = auth_header(await admin_token(client))
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))
    manager = await make_staff_with_role(client, admin_headers, "auction_manager", "mgrpublic")
    mh = manager["headers"]

    auction_resp = await client.post("/api/v1/admin/auctions", json=auction_payload("Public auction"), headers=mh)
    assert auction_resp.status_code == 201, auction_resp.text
    aid = response_data(auction_resp)["id"]

    # lot A: Toyota Corolla 2018 sedan, starts_drives, 400k, yard A
    base_a = await make_base(client, admin_headers, with_listing=True)
    listing_a = await publish_listing(client, admin_headers, admin2_headers, base_a)

    # lot B: same make/model but 2021 pickup, starts_not_drives, disposal, 650k, yard B
    base_b = await make_base(client, admin_headers, with_listing=True)
    vehicle_b = base_b["vehicle_id"]
    patched_vehicle = await client.patch(
        f"/api/v1/admin/vehicles/{vehicle_b}",
        json={"year_of_manufacture": 2021, "body_type": "pickup", "row_version": 1},
        headers=admin_headers,
    )
    assert patched_vehicle.status_code == 200, patched_vehicle.text
    patched_listing = await client.patch(
        f"/api/v1/admin/listings/{base_b['listing']['id']}",
        json={
            "runs": "starts_not_drives",
            "sale_reason": "disposal",
            "valuation_amount": "900000.00",
            "reserve_amount": "700000.00",
            "notes_public": "Strong pickup",
            "row_version": 1,
        },
        headers=admin_headers,
    )
    assert patched_listing.status_code == 200, patched_listing.text
    listing_b = await publish_listing(client, admin_headers, admin2_headers, base_b)

    # unpublished auction with a lot must stay invisible
    draft_resp = await client.post("/api/v1/admin/auctions", json=auction_payload("Draft hidden auction"), headers=mh)
    assert draft_resp.status_code == 201, draft_resp.text
    draft_id = response_data(draft_resp)["id"]
    base_c = await make_base(client, admin_headers, with_listing=True)
    listing_c = await publish_listing(client, admin_headers, admin2_headers, base_c)
    draft_lot_resp = await client.post(
        f"/api/v1/admin/auctions/{draft_id}/lots",
        json={"listing_id": listing_c["id"], "lot_number": "H1", "opening_bid": "300000.00"},
        headers=mh,
    )
    assert draft_lot_resp.status_code == 201, draft_lot_resp.text
    hidden_lot_id = response_data(draft_lot_resp)["id"]
    assert (await client.get(f"/api/v1/public/lots/{hidden_lot_id}")).status_code == 404
    hidden_search = await client.get("/api/v1/public/lots", params={"auction_id": draft_id})
    assert hidden_search.status_code == 200 and response_data(hidden_search)["items"] == []
    public_auctions = await client.get("/api/v1/public/auctions")
    assert public_auctions.status_code == 200
    assert all(a["id"] != draft_id for a in response_data(public_auctions)["items"])
    assert (await client.get(f"/api/v1/public/auctions/{draft_id}")).status_code == 404

    # add two lots to the public auction and publish
    lot_a_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": listing_a["id"], "lot_number": "PUBA", "opening_bid": "400000.00"},
        headers=mh,
    )
    assert lot_a_resp.status_code == 201, lot_a_resp.text
    lot_b_resp = await client.post(
        f"/api/v1/admin/auctions/{aid}/lots",
        json={"listing_id": listing_b["id"], "lot_number": "PUBB", "opening_bid": "650000.00"},
        headers=mh,
    )
    assert lot_b_resp.status_code == 201, lot_b_resp.text
    lot_a, lot_b = response_data(lot_a_resp), response_data(lot_b_resp)
    pub_resp = await client.post(f"/api/v1/admin/auctions/{aid}/publish", headers=mh)
    assert pub_resp.status_code == 200, pub_resp.text

    # public auction detail includes both lots
    pub_auction = await client.get(f"/api/v1/public/auctions/{aid}")
    assert pub_auction.status_code == 200, pub_auction.text
    assert len(response_data(pub_auction)["lots"]) == 2
    assert {l["id"] for l in response_data(pub_auction)["lots"]} == {lot_a["id"], lot_b["id"]}

    # combined filters
    listing_a_detail = await client.get(f"/api/v1/admin/listings/{listing_a['id']}", headers=admin_headers)
    make_id = response_data(listing_a_detail)["make_id"]
    model_id = response_data(listing_a_detail)["model_id"]
    combined = await client.get(
        "/api/v1/public/lots",
        params={
            "auction_id": aid,
            "make_id": make_id,
            "model_id": model_id,
            "year_from": 2018,
            "year_to": 2018,
            "condition": "starts_drives",
            "category": "sedan",
            "price_min": "350000",
            "price_max": "450000",
            "yard_id": base_a["yard_id"],
        },
    )
    assert combined.status_code == 200, combined.text
    assert [l["id"] for l in response_data(combined)["items"]] == [lot_a["id"]]

    pickup = await client.get(
        "/api/v1/public/lots",
        params={
            "auction_id": aid,
            "condition": "starts_not_drives",
            "category": "pickup",
            "price_min": "600000",
            "yard_id": base_b["yard_id"],
        },
    )
    assert pickup.status_code == 200, pickup.text
    assert [l["id"] for l in response_data(pickup)["items"]] == [lot_b["id"]]

    none_match = await client.get(
        "/api/v1/public/lots", params={"auction_id": aid, "yard_id": base_a["yard_id"], "price_max": "300000"}
    )
    assert none_match.status_code == 200 and response_data(none_match)["items"] == []

    # sort and pagination
    desc = await client.get("/api/v1/public/lots", params={"auction_id": aid, "sort": "price_desc"})
    assert [l["id"] for l in response_data(desc)["items"]] == [lot_b["id"], lot_a["id"]]
    asc = await client.get("/api/v1/public/lots", params={"auction_id": aid, "sort": "price_asc"})
    assert [l["id"] for l in response_data(asc)["items"]] == [lot_a["id"], lot_b["id"]]
    page1 = await client.get("/api/v1/public/lots", params={"auction_id": aid, "limit": 1})
    assert len(response_data(page1)["items"]) == 1 and response_data(page1)["next_cursor"]
    page2 = await client.get(
        "/api/v1/public/lots", params={"auction_id": aid, "limit": 1, "cursor": response_data(page1)["next_cursor"]}
    )
    assert len(response_data(page2)["items"]) == 1 and response_data(page2)["items"][0]["id"] != response_data(page1)["items"][0]["id"]
    assert response_data(page2)["next_cursor"] is None

    # invalid filters
    assert (await client.get("/api/v1/public/lots", params={"condition": "weird"})).status_code == 422
    assert (await client.get("/api/v1/public/lots", params={"yard_id": "not-a-uuid"})).status_code == 422
    assert (await client.get("/api/v1/public/lots", params={"sort": "random"})).status_code == 422

    # public lot detail hides reserve internals and includes media/conditions/watcher count
    detail_resp = await client.get(f"/api/v1/public/lots/{lot_a['id']}")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = response_data(detail_resp)
    for key in ("reserve_snapshot", "reserve_amount", "reserve_decisions", "sha256", "storage_key"):
        assert key not in detail
    assert detail["watcher_count"] == 0
    assert len(detail["media"]) >= len(REQUIRED_SHOTS)
    assert "condition_items" in detail and "damage_points" in detail
    assert all("sha256" not in m and "storage_key" not in m for m in detail["media"])

    # watchlist
    bidder1 = await register_bidder(client, full_name="Watch One")
    bidder2 = await register_bidder(client, full_name="Watch Two")
    b1h = auth_header(bidder1["access_token"])
    b2h = auth_header(bidder2["access_token"])
    assert (await client.get("/api/v1/me/watchlist")).status_code == 401
    assert (await client.post("/api/v1/me/watchlist", json={"listing_id": listing_a["id"]})).status_code == 401

    added = await client.post("/api/v1/me/watchlist", json={"listing_id": listing_a["id"], "source": "web"}, headers=b1h)
    assert added.status_code == 201, added.text
    assert response_data(added)["listing_id"] == listing_a["id"]
    assert response_data(added).get("watcher_count") == 1
    assert response_data(added)["lot_id"] == lot_a["id"]
    duplicate = await client.post("/api/v1/me/watchlist", json={"listing_id": listing_a["id"]}, headers=b1h)
    assert duplicate.status_code == 200, duplicate.text
    assert response_data(duplicate).get("watcher_count") == 1
    second = await client.post("/api/v1/me/watchlist", json={"lot_id": lot_b["id"], "source": "phone"}, headers=b2h)
    assert second.status_code == 201, second.text
    assert response_data(second)["listing_id"] == listing_b["id"]
    mine = await client.get("/api/v1/me/watchlist", headers=b1h)
    assert mine.status_code == 200, mine.text
    assert [i["listing_id"] for i in response_data(mine)["items"]] == [listing_a["id"]]
    detail_after = await client.get(f"/api/v1/public/lots/{lot_a['id']}")
    assert response_data(detail_after)["watcher_count"] == 1
    detail_b = await client.get(f"/api/v1/public/lots/{lot_b['id']}")
    assert response_data(detail_b)["watcher_count"] == 1

    # adding an unpublished/draft listing is refused
    draft_base = await make_base(client, admin_headers, with_listing=True)
    draft_denied = await client.post(
        "/api/v1/me/watchlist", json={"listing_id": draft_base["listing"]["id"]}, headers=b1h
    )
    assert draft_denied.status_code == 409, draft_denied.text

    removed = await client.delete(f"/api/v1/me/watchlist/{listing_a['id']}", headers=b1h)
    assert removed.status_code == 200, removed.text
    assert response_data(removed)["removed"] is True
    removed_again = await client.delete(f"/api/v1/me/watchlist/{listing_a['id']}", headers=b1h)
    assert removed_again.status_code == 404
    detail_final = await client.get(f"/api/v1/public/lots/{lot_a['id']}")
    assert response_data(detail_final)["watcher_count"] == 0
