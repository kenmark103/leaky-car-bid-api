from pathlib import Path

from tests.utils import (
    admin_token,
    auth_header,
    owner_conn,
    register_bidder,
    response_data,
)

SEED_SQL = (Path(__file__).resolve().parent.parent / "db" / "seed" / "03_vehicles.sql").read_text(encoding="utf-8")


async def test_public_catalogue_and_seed_idempotent(client):
    makes = await client.get("/api/v1/public/makes")
    assert makes.status_code == 200, makes.text
    body = response_data(makes)
    assert body["items"] and "next_cursor" in body
    names = [m["name"] for m in body["items"]]
    assert any(n.lower() == "toyota" for n in names)

    toyota = next(m for m in body["items"] if m["name"] == "Toyota")
    models = await client.get("/api/v1/public/models", params={"make_id": toyota["id"]})
    assert models.status_code == 200
    assert any(m["name"] == "Corolla" for m in response_data(models)["items"])

    # Seed is idempotent: running it twice leaves counts unchanged.
    conn = await owner_conn()
    try:
        before = (await conn.fetchrow("SELECT count(*) AS m FROM lb.makes")).__getitem__("m")
        before_md = (await conn.fetchrow("SELECT count(*) AS m FROM lb.models")).__getitem__("m")
        for _ in range(2):
            await conn.execute(SEED_SQL)
        after = (await conn.fetchrow("SELECT count(*) AS m FROM lb.makes")).__getitem__("m")
        after_md = (await conn.fetchrow("SELECT count(*) AS m FROM lb.models")).__getitem__("m")
        assert (before, before_md) == (after, after_md)
        assert after >= 16 and after_md >= 45
    finally:
        await conn.close()


async def test_admin_catalogue_crud_and_stale_version(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    make = await client.post("/api/v1/admin/makes", json={"name": "TestMarque"}, headers=headers)
    assert make.status_code == 201, make.text
    make_body = response_data(make)
    assert make_body["row_version"] == 1

    stale = await client.patch(
        f"/api/v1/admin/makes/{make_body['id']}",
        json={"name": "TestMarque2", "row_version": 99},
        headers=headers,
    )
    assert stale.status_code == 409 and response_data(stale)["error"]["code"] == "stale_version"

    renamed = await client.patch(
        f"/api/v1/admin/makes/{make_body['id']}",
        json={"name": "TestMarque2", "row_version": 1},
        headers=headers,
    )
    assert renamed.status_code == 200 and response_data(renamed)["name"] == "TestMarque2"

    model = await client.post(
        "/api/v1/admin/models",
        json={"make_id": make_body["id"], "name": "Model A", "body_type": "sedan"},
        headers=headers,
    )
    assert model.status_code == 201, model.text
    model_id = response_data(model)["id"]

    vehicle = await client.post(
        "/api/v1/admin/vehicles",
        json={
            "chassis_number": "jt1234567890test",
            "make_id": make_body["id"],
            "model_id": model_id,
            "year_of_manufacture": 2020,
            "fuel": "petrol",
            "transmission": "automatic",
            "drive": "2wd",
            "steering": "right",
        },
        headers=headers,
    )
    assert vehicle.status_code == 201, vehicle.text
    v = response_data(vehicle)
    assert v["chassis_number"] == "JT1234567890TEST"
    pub = await client.get(f"/api/v1/public/vehicles/{v['id']}")
    assert pub.status_code == 200 and response_data(pub)["make_name"] == "TestMarque2"

    bad_vehicle = await client.post(
        "/api/v1/admin/vehicles",
        json={"chassis_number": "JT0000000000002", "make_id": await toyota_make_id(client), "model_id": model_id},
        headers=headers,
    )
    assert bad_vehicle.status_code == 422

    updated = await client.patch(
        f"/api/v1/admin/vehicles/{v['id']}",
        json={"colour": "Silver", "row_version": 1},
        headers=headers,
    )
    assert updated.status_code == 200 and response_data(updated)["colour"] == "Silver"
    conflict = await client.patch(
        f"/api/v1/admin/vehicles/{v['id']}",
        json={"colour": "Blue", "row_version": 1},
        headers=headers,
    )
    assert conflict.status_code == 409


def toyota_make_id_from(items):
    return next(m["id"] for m in items if m["name"].startswith("Toyota"))


async def toyota_make_id(client):
    makes = await client.get("/api/v1/public/makes", params={"q": "Toyota"})
    return toyota_make_id_from(response_data(makes)["items"])


async def test_settings_draft_tiers_bands_and_publish_needs_approval(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    current = await client.get("/api/v1/public/settings")
    assert current.status_code == 200 and response_data(current)["status"] == "in_force"

    created = await client.post(
        "/api/v1/admin/settings/versions",
        json={
            "effective_from": "2026-01-01",
            "lots_per_deposit": 2,
            "mpesa_limit": "200000.00",
            "premium_rate": "10.00",
            "vat_rate": "16.00",
            "first_payment_pct": "25.00",
            "first_payment_hours": 24,
            "balance_days": 7,
            "reminder_offsets_h": [24, 6],
            "bank_deposit_lead_days": 2,
            "bidder_retention_years": 7,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    version = response_data(created)
    assert version["status"] == "draft"
    vid = version["id"]

    tier = await client.post(
        f"/api/v1/admin/settings/versions/{vid}/tiers",
        json={"tier_no": 1, "valuation_max": "500000.00", "deposit_amount": "25000.00", "methods": ["mpesa", "bank"]},
        headers=headers,
    )
    assert tier.status_code == 201, tier.text
    band = await client.post(
        f"/api/v1/admin/settings/versions/{vid}/increment-bands",
        json={"from_amount": "0.00", "to_amount": "100000.00", "increment": "1000.00"},
        headers=headers,
    )
    assert band.status_code == 201, band.text
    bad_band = await client.post(
        f"/api/v1/admin/settings/versions/{vid}/increment-bands",
        json={"from_amount": "200.00", "to_amount": "100.00", "increment": "1000.00"},
        headers=headers,
    )
    assert bad_band.status_code == 422

    bogus_approval = "99999999-9999-9999-9999-999999999999"
    refused = await client.post(
        f"/api/v1/admin/settings/versions/{vid}/publish",
        json={"approval_id": bogus_approval},
        headers=headers,
    )
    assert refused.status_code in (403, 409, 422), refused.text
    still = await client.get(f"/api/v1/admin/settings/versions/{vid}", headers=headers)
    assert response_data(still)["status"] == "draft"

    # the in-force version is still the seeded one
    current_after = await client.get("/api/v1/public/settings")
    assert response_data(current_after)["version_no"] == 1


async def test_terms_acceptance_and_faqs(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    bidder = await register_bidder(client, full_name="Terms Bidder")
    bheaders = auth_header(bidder["access_token"])

    cur = await client.get("/api/v1/public/terms/current")
    assert cur.status_code == 200 and response_data(cur)["status"] == "published"

    created = await client.post(
        "/api/v1/admin/terms",
        json={"body_md": "# New terms\n\nAll bids are binding and deposits are non-refundable.", "must_accept_before_bid": True},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    tid = response_data(created)["id"]
    draft_accept = await client.post(f"/api/v1/me/terms/{tid}/accept", headers=bheaders)
    assert draft_accept.status_code == 409

    pub = await client.post(f"/api/v1/admin/terms/{tid}/publish", headers=headers)
    assert pub.status_code == 200 and response_data(pub)["status"] == "published"
    old = await client.get("/api/v1/public/terms/current")
    assert response_data(old)["id"] == tid

    accepted = await client.post(f"/api/v1/me/terms/{tid}/accept", headers=bheaders)
    assert accepted.status_code == 200, accepted.text
    twice = await client.post(f"/api/v1/me/terms/{tid}/accept", headers=bheaders)
    assert twice.status_code == 200 and response_data(twice)["id"] == response_data(accepted)["id"]
    mine = await client.get("/api/v1/me/terms/acceptances", headers=bheaders)
    assert any(a["terms_version_id"] == tid for a in response_data(mine)["items"])

    faq = await client.post(
        "/api/v1/admin/faqs",
        json={"topic": "Deposits", "question": "How much is the deposit?", "answer": "It depends on the valuation tier.", "status": "published"},
        headers=headers,
    )
    assert faq.status_code == 201, faq.text
    public = await client.get("/api/v1/public/faqs", params={"topic": "Deposits"})
    assert any(f["id"] == response_data(faq)["id"] for f in response_data(public)["items"])
    changed = await client.patch(
        f"/api/v1/admin/faqs/{response_data(faq)['id']}",
        json={"answer": "Deposits start at KES 25,000.", "row_version": 1},
        headers=headers,
    )
    assert changed.status_code == 200 and "25,000" in response_data(changed)["answer"]
    stale = await client.patch(
        f"/api/v1/admin/faqs/{response_data(faq)['id']}",
        json={"answer": "Stale", "row_version": 1},
        headers=headers,
    )
    assert stale.status_code == 409


async def test_yards_admin_crud_and_public_read(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    created = await client.post(
        "/api/v1/admin/yards",
        json={"code": "nbo-main", "name": "Nairobi Main Yard", "address": "Industrial Area", "phone": "+254700111222"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    yard = response_data(created)
    assert yard["code"] == "NBO-MAIN"
    yid = yard["id"]

    hours = await client.put(
        f"/api/v1/admin/yards/{yid}/hours",
        json={"days": [
            {"weekday": 1, "open": True, "opens_at": "08:00:00", "closes_at": "17:00:00"},
            {"weekday": 2, "open": False},
        ]},
        headers=headers,
    )
    assert hours.status_code == 200, hours.text
    assert len(response_data(hours)["items"]) == 2
    bad_hours = await client.put(
        f"/api/v1/admin/yards/{yid}/hours",
        json={"days": [{"weekday": 3, "open": True, "opens_at": "17:00:00", "closes_at": "08:00:00"}]},
        headers=headers,
    )
    assert bad_hours.status_code == 422

    rules = await client.put(
        f"/api/v1/admin/yards/{yid}/booking-rules",
        json={"visit_minutes": 30, "people_per_visit": 2, "video_minutes": 15, "video_clerks": 1, "cutoff_hours": 24, "no_show_limit": 2},
        headers=headers,
    )
    assert rules.status_code == 200 and response_data(rules)["visit_minutes"] == 30
    stale_rules = await client.put(
        f"/api/v1/admin/yards/{yid}/booking-rules",
        json={"visit_minutes": 45, "people_per_visit": 2, "video_minutes": 15, "video_clerks": 1, "cutoff_hours": 24, "no_show_limit": 2, "row_version": 99},
        headers=headers,
    )
    assert stale_rules.status_code == 409
    rules2 = await client.put(
        f"/api/v1/admin/yards/{yid}/booking-rules",
        json={"visit_minutes": 45, "people_per_visit": 2, "video_minutes": 15, "video_clerks": 1, "cutoff_hours": 24, "no_show_limit": 2, "row_version": 1},
        headers=headers,
    )
    assert rules2.status_code == 200 and response_data(rules2)["visit_minutes"] == 45

    closure = await client.post(
        "/api/v1/admin/yard-closures",
        json={"yard_id": yid, "date": "2026-12-25", "reason": "Christmas Day"},
        headers=headers,
    )
    assert closure.status_code == 201, closure.text
    cid = response_data(closure)["id"]
    patched = await client.patch(
        f"/api/v1/admin/yard-closures/{cid}",
        json={"reason": "Christmas holiday", "row_version": 1},
        headers=headers,
    )
    assert patched.status_code == 200 and response_data(patched)["reason"] == "Christmas holiday"

    pub = await client.get(f"/api/v1/public/yards/{yid}")
    assert pub.status_code == 200, pub.text
    body = response_data(pub)
    assert body["name"] == "Nairobi Main Yard"
    assert len(body["hours"]) == 2
    assert body["booking_rules"]["visit_minutes"] == 45
    assert len(body["closures"]) == 1

    listed = await client.get("/api/v1/public/yards")
    assert any(y["id"] == yid for y in response_data(listed)["items"])

    updated = await client.patch(
        f"/api/v1/admin/yards/{yid}",
        json={"status": "closed", "row_version": 1},
        headers=headers,
    )
    assert updated.status_code == 200 and response_data(updated)["status"] == "closed"
    hidden = await client.get(f"/api/v1/public/yards/{yid}")
    assert hidden.status_code == 404

    # yard clerk lacks yard.manage
    from tests.utils import staff_login, unique_email, unique_mobile

    email = unique_email("yardclerk")
    invited = await client.post(
        "/api/v1/admin/staff",
        json={"full_name": "Yard Clerk Two", "email": email, "mobile_e164": unique_mobile()},
        headers=headers,
    )
    staff = response_data(invited)
    sid = staff["id"]
    await client.post("/api/v1/auth/staff/activate", json={"invite_token": staff["invite_token"]})
    await client.post(f"/api/v1/admin/staff/{sid}/roles", json={"role_code": "yard_clerk", "reason": "yard"}, headers=headers)
    clerk = await staff_login(client, email)
    denied = await client.get("/api/v1/admin/yards", headers=auth_header(clerk["access_token"]))
    assert denied.status_code == 403
