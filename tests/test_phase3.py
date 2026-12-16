import json
import uuid

from tests.utils import (
    admin_token,
    auth_header,
    register_bidder,
    response_data,
    staff_login,
    unique_email,
    unique_mobile,
)

REQUIRED_SHOTS = ["front_3_4", "rear_3_4", "left_side", "right_side", "interior_dashboard", "engine_bay", "vin_plate"]


def jpeg_with_exif() -> bytes:
    payload = b"Exif\x00\x00GPS" + bytes(range(32))
    segment = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
    return b"\xff\xd8" + segment + b"\xff\xd9"


def unique_chassis(prefix: str = "CH") -> str:
    return f"{prefix}{uuid.uuid4().hex[:14].upper()}"[:64]


async def make_catalogue_refs(client) -> tuple[int, int]:
    makes = await client.get("/api/v1/public/makes", params={"q": "Toyota"})
    toyota = next(m for m in response_data(makes)["items"] if m["name"] == "Toyota")
    models = await client.get("/api/v1/public/models", params={"make_id": toyota["id"]})
    corolla = next(m for m in response_data(models)["items"] if m["name"] == "Corolla")
    return toyota["id"], corolla["id"]


async def make_base(client, headers, *, with_listing: bool = False, chassis: str | None = None, consignor_id: str | None = None, yard_id: str | None = None):
    suffix = uuid.uuid4().hex[:8]
    if not yard_id:
        yard = await client.post(
            "/api/v1/admin/yards",
            json={"code": f"yd{suffix}", "name": f"Yard {suffix}", "address": "Industrial Area", "phone": "+254700111222"},
            headers=headers,
        )
        assert yard.status_code == 201, yard.text
        yard_id = response_data(yard)["id"]
    if not consignor_id:
        consignor = await client.post(
            "/api/v1/admin/consignors",
            json={
                "name": f"Consignor {suffix}",
                "type": "bank",
                "contact_name": "Jane Doe",
                "phone": "+254711111111",
                "statement_email": f"consignor.{suffix}@example.com",
            },
            headers=headers,
        )
        assert consignor.status_code == 201, consignor.text
        consignor_id = response_data(consignor)["id"]
    make_id, model_id = await make_catalogue_refs(client)
    vehicle = await client.post(
        "/api/v1/admin/vehicles",
        json={
            "chassis_number": chassis or unique_chassis(),
            "make_id": make_id,
            "model_id": model_id,
            "year_of_manufacture": 2018,
            "body_type": "sedan",
            "colour": "White",
            "fuel": "petrol",
            "transmission": "automatic",
            "drive": "2wd",
            "steering": "right",
        },
        headers=headers,
    )
    assert vehicle.status_code == 201, vehicle.text
    result = {"yard_id": yard_id, "consignor_id": consignor_id, "vehicle_id": response_data(vehicle)["id"]}
    if with_listing:
        listing = await client.post(
            "/api/v1/admin/listings",
            json={
                "vehicle_id": result["vehicle_id"],
                "consignor_id": consignor_id,
                "yard_id": yard_id,
                "sale_reason": "repossession",
                "runs": "starts_drives",
                "valuation_amount": "500000.00",
                "reserve_amount": "300000.00",
                "consignor_reference": f"REF-{suffix}",
            },
            headers=headers,
        )
        assert listing.status_code == 201, listing.text
        result["listing"] = response_data(listing)
    return result


async def make_staff_with_role(client, admin_headers, role_code: str, label: str) -> dict:
    email = unique_email(label)
    invited = await client.post(
        "/api/v1/admin/staff",
        json={"full_name": f"{label.title()} Staff", "email": email, "mobile_e164": unique_mobile()},
        headers=admin_headers,
    )
    assert invited.status_code == 201, invited.text
    staff = response_data(invited)
    sid = staff["id"]
    activated = await client.post("/api/v1/auth/staff/activate", json={"invite_token": staff["invite_token"]})
    assert activated.status_code == 200, activated.text
    granted = await client.post(
        f"/api/v1/admin/staff/{sid}/roles",
        json={"role_code": role_code, "reason": f"test {role_code}"},
        headers=admin_headers,
    )
    if granted.status_code == 409 and role_code == "finance":
        staff_role_id = str(uuid.uuid4())
        approval = await client.post(
            "/api/v1/admin/approvals",
            json={
                "type": "role_grant",
                "subject_type": "staff_role",
                "subject_id": staff_role_id,
                "reason": f"test {role_code}",
                "payload_after": {"staff_id": sid, "role_id": 3},
            },
            headers=admin_headers,
        )
        assert approval.status_code == 201, approval.text
        approver = auth_header(await admin_token(client, "admin2@leakeybid.test"))
        approved = await client.post(
            f"/api/v1/admin/approvals/{response_data(approval)['id']}/approve",
            json={"note": "approved for test"},
            headers=approver,
        )
        assert approved.status_code == 200, approved.text
        granted = await client.post(
            f"/api/v1/admin/staff/{sid}/roles",
            json={"role_code": role_code, "reason": f"test {role_code}", "approval_id": response_data(approval)["id"], "staff_role_id": staff_role_id},
            headers=admin_headers,
        )
    assert granted.status_code == 201, granted.text
    session = await staff_login(client, email)
    return {"id": sid, "email": email, "headers": auth_header(session["access_token"])}


async def upload_photo(client, headers, listing_id: str, shot_type: str, data: bytes | None = None):
    return await client.post(
        f"/api/v1/admin/listings/{listing_id}/media",
        files={"file": ("photo.jpg", data or jpeg_with_exif(), "image/jpeg")},
        data={"kind": "photo", "shot_type_code": shot_type},
        headers=headers,
    )


async def test_listing_review_publish_missing_shots_and_approval(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    admin2_headers = auth_header(await admin_token(client, "admin2@leakeybid.test"))

    base = await make_base(client, headers, with_listing=True)
    listing_id = base["listing"]["id"]
    assert base["listing"]["status"] == "draft"

    # stale row_version returns 409
    stale = await client.patch(
        f"/api/v1/admin/listings/{listing_id}",
        json={"notes_public": "Stale note", "row_version": 99},
        headers=headers,
    )
    assert stale.status_code == 409 and response_data(stale)["error"]["code"] == "stale_version"
    edited = await client.patch(
        f"/api/v1/admin/listings/{listing_id}",
        json={"notes_public": "Clean repomobile", "row_version": 1},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    version = response_data(edited)["row_version"]
    assert version == 2

    # submit validation lists all errors, not just the first
    base_bad = await make_base(client, headers)
    second = await client.post(
        "/api/v1/admin/listings",
        json={"vehicle_id": base_bad["vehicle_id"], "consignor_id": base_bad["consignor_id"], "yard_id": base_bad["yard_id"]},
        headers=headers,
    )
    assert second.status_code == 201, second.text
    validation = await client.post(f"/api/v1/admin/listings/{response_data(second)['id']}/submit", headers=headers)
    assert validation.status_code == 422, validation.text
    err_body = response_data(validation)["error"]
    assert err_body["code"] == "validation_failed"
    fields = {e["field"] for e in err_body["details"]["errors"]}
    assert {"valuation_amount", "reserve_amount", "sale_reason", "runs"}.issubset(fields)
    assert len(err_body["details"]["errors"]) >= 4

    # submit -> creator cannot review own listing -> reviewer sends back -> resubmit -> approve
    submitted = await client.post(f"/api/v1/admin/listings/{listing_id}/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    assert response_data(submitted)["status"] == "in_review"

    self_review = await client.post(
        f"/api/v1/admin/listings/{listing_id}/review",
        json={"outcome": "approved", "note": "self"},
        headers=headers,
    )
    assert self_review.status_code == 409 and response_data(self_review)["error"]["code"] == "reviewer_not_creator"

    sent_back = await client.post(
        f"/api/v1/admin/listings/{listing_id}/review",
        json={"outcome": "sent_back", "note": "Add photos"},
        headers=admin2_headers,
    )
    assert sent_back.status_code == 200, sent_back.text
    assert response_data(sent_back)["status"] == "draft"
    assert response_data(sent_back)["review_outcome"] == "sent_back"

    again = await client.post(f"/api/v1/admin/listings/{listing_id}/submit", headers=headers)
    assert again.status_code == 200, again.text
    approved = await client.post(
        f"/api/v1/admin/listings/{listing_id}/review",
        json={"outcome": "approved", "note": "OK"},
        headers=admin2_headers,
    )
    assert approved.status_code == 200, approved.text
    assert response_data(approved)["status"] == "in_review" and response_data(approved)["review_outcome"] == "approved"

    # missing required shots blocks publishing
    blocked = await client.post(f"/api/v1/admin/listings/{listing_id}/publish", headers=headers)
    assert blocked.status_code == 422, blocked.text
    blocked_body = response_data(blocked)["error"]
    assert blocked_body["code"] == "missing_shots"
    assert set(blocked_body["details"]["missing"]) == set(REQUIRED_SHOTS)

    # media upload strips EXIF and does not expose hashes
    first_media = await upload_photo(client, headers, listing_id, "front_3_4")
    assert first_media.status_code == 201, first_media.text
    media = response_data(first_media)
    assert media["exif_stripped"] is True
    assert media["shot_type_code"] == "front_3_4"
    assert "sha256" not in media
    sharp = await client.patch(
        f"/api/v1/admin/media/{media['id']}",
        json={"sort_order": 5, "row_version": 1},
        headers=headers,
    )
    assert sharp.status_code == 200 and response_data(sharp)["sort_order"] == 5
    bad_media = await upload_photo(client, headers, listing_id, "not_a_shot")
    assert bad_media.status_code == 422
    for shot in REQUIRED_SHOTS[1:]:
        uploaded = await upload_photo(client, headers, listing_id, shot)
        assert uploaded.status_code == 201, uploaded.text

    published = await client.post(f"/api/v1/admin/listings/{listing_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    pub_body = response_data(published)
    assert pub_body["status"] == "published" and pub_body["published_at"] is not None
    assert len(pub_body["media"]) == len(REQUIRED_SHOTS)
    assert len(pub_body["status_events"]) >= 4

    # a second listing can be published with an approved missing_shots request
    base2 = await make_base(client, headers, with_listing=True)
    lid2 = base2["listing"]["id"]
    assert (await client.post(f"/api/v1/admin/listings/{lid2}/submit", headers=headers)).status_code == 200
    assert (await client.post(f"/api/v1/admin/listings/{lid2}/review", json={"outcome": "approved"}, headers=admin2_headers)).status_code == 200
    request = await client.post(
        "/api/v1/admin/approvals",
        json={"type": "missing_shots", "subject_type": "listing", "subject_id": lid2, "reason": "photographer unavailable"},
        headers=headers,
    )
    assert request.status_code == 201, request.text
    approval_id = response_data(request)["id"]

    supervisor = await make_staff_with_role(client, headers, "supervisor", "supervisor")
    # admin role cannot approve missing shots (approver is not allowed)
    denied = await client.post(f"/api/v1/admin/approvals/{approval_id}/approve", json={"note": "no"}, headers=headers)
    assert denied.status_code == 403
    approved_req = await client.post(
        f"/api/v1/admin/approvals/{approval_id}/approve",
        json={"note": "approved by supervisor"},
        headers=supervisor["headers"],
    )
    assert approved_req.status_code == 200, approved_req.text
    assert response_data(approved_req)["status"] == "approved"

    publish_approved = await client.post(
        f"/api/v1/admin/listings/{lid2}/publish",
        json={"missing_shots_approval_id": approval_id},
        headers=headers,
    )
    assert publish_approved.status_code == 200, publish_approved.text
    assert response_data(publish_approved)["status"] == "published"
    assert response_data(publish_approved)["missing_shots_approval_id"] == approval_id

    # the same approval cannot be used again
    base3 = await make_base(client, headers, with_listing=True)
    lid3 = base3["listing"]["id"]
    assert (await client.post(f"/api/v1/admin/listings/{lid3}/submit", headers=headers)).status_code == 200
    assert (await client.post(f"/api/v1/admin/listings/{lid3}/review", json={"outcome": "approved"}, headers=admin2_headers)).status_code == 200
    reused = await client.post(
        f"/api/v1/admin/listings/{lid3}/publish",
        json={"missing_shots_approval_id": approval_id},
        headers=headers,
    )
    assert reused.status_code == 409, reused.text


async def test_reserve_change_approval_and_document_versions(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    supervisor = await make_staff_with_role(client, headers, "supervisor", "reserveapprover")
    approver_headers = supervisor["headers"]

    base = await make_base(client, headers, with_listing=True)
    listing_id = base["listing"]["id"]

    doc = await client.post(
        "/api/v1/admin/documents",
        files={"file": ("reserve-letter.pdf", b"%PDF-1.4 reserve letter", "application/pdf")},
        data={"owner_type": "listing", "owner_id": listing_id, "kind": "instruction_letter", "visibility": "staff"},
        headers=headers,
    )
    assert doc.status_code == 201, doc.text
    doc1 = response_data(doc)
    assert "sha256" not in doc1 and doc1["url"].startswith("/storage/")

    change = await client.post(
        f"/api/v1/admin/listings/{listing_id}/reserve-changes",
        json={"new_amount": "350000.00", "reason": "Consignor lowered reserve", "document_id": doc1["id"]},
        headers=headers,
    )
    assert change.status_code == 201, change.text
    change_body = response_data(change)
    rc_id = change_body["reserve_change"]["id"]
    approval_id = change_body["approval_request"]["id"]
    assert change_body["reserve_change"]["status"] == "pending"
    assert change_body["approval_request"]["status"] == "pending"
    # bound values were captured from the row
    assert float(change_body["approval_request"]["payload_after"]["new_amount"]) == 350000.0

    self_approve = await client.post(f"/api/v1/admin/approvals/{approval_id}/approve", json={"note": "self"}, headers=headers)
    assert self_approve.status_code == 403 and response_data(self_approve)["error"]["code"] == "self_approval_forbidden"

    approved = await client.post(f"/api/v1/admin/approvals/{approval_id}/approve", json={"note": "second person"}, headers=approver_headers)
    assert approved.status_code == 200, approved.text
    assert response_data(approved)["status"] == "approved"

    applied = await client.post(
        f"/api/v1/admin/listings/{listing_id}/reserve-changes/{rc_id}/apply",
        json={"approval_id": approval_id},
        headers=headers,
    )
    assert applied.status_code == 200, applied.text
    assert response_data(applied)["status"] == "applied"

    listing = await client.get(f"/api/v1/admin/listings/{listing_id}", headers=headers)
    assert listing.status_code == 200
    assert response_data(listing)["reserve_amount"] == "350000.00"
    assert any(rc["id"] == rc_id for rc in response_data(listing)["reserve_changes"])
    assert any(d["id"] == doc1["id"] for d in response_data(listing)["documents"])

    # same approval cannot be reused for another reserve change
    change2 = await client.post(
        f"/api/v1/admin/listings/{listing_id}/reserve-changes",
        json={"new_amount": "360000.00", "reason": "Another change", "document_id": doc1["id"]},
        headers=headers,
    )
    assert change2.status_code == 201, change2.text
    rc2_id = response_data(change2)["reserve_change"]["id"]
    reuse = await client.post(
        f"/api/v1/admin/listings/{listing_id}/reserve-changes/{rc2_id}/apply",
        json={"approval_id": approval_id},
        headers=headers,
    )
    assert reuse.status_code == 409, reuse.text
    rejected = await client.post(
        f"/api/v1/admin/listings/{listing_id}/reserve-changes/{rc2_id}/reject",
        json={"reason": "Not needed", "row_version": 1},
        headers=headers,
    )
    assert rejected.status_code == 200, rejected.text
    assert response_data(rejected)["status"] == "rejected"

    # documents version chain
    doc2_resp = await client.post(
        "/api/v1/admin/documents",
        files={"file": ("reserve-letter-v2.pdf", b"%PDF-1.4 reserve letter v2", "application/pdf")},
        data={
            "owner_type": "listing",
            "owner_id": listing_id,
            "kind": "instruction_letter",
            "visibility": "staff",
            "supersedes_id": doc1["id"],
        },
        headers=headers,
    )
    assert doc2_resp.status_code == 201, doc2_resp.text
    doc2 = response_data(doc2_resp)
    fetched2 = await client.get(f"/api/v1/admin/documents/{doc2['id']}", headers=headers)
    assert fetched2.status_code == 200
    assert [d["id"] for d in response_data(fetched2)["previous_versions"]] == [doc1["id"]]
    fetched1 = await client.get(f"/api/v1/admin/documents/{doc1['id']}", headers=headers)
    assert [d["id"] for d in response_data(fetched1)["newer_versions"]] == [doc2["id"]]
    signed = await client.patch(
        f"/api/v1/admin/documents/{doc2['id']}",
        json={"signed": True, "row_version": 1},
        headers=headers,
    )
    assert signed.status_code == 200, signed.text
    assert response_data(signed)["signed"] is True and response_data(signed)["signed_at"] is not None

    other = await make_base(client, headers, with_listing=True)
    cross_owner = await client.post(
        "/api/v1/admin/documents",
        files={"file": ("wrong.pdf", b"%PDF-1.4 other", "application/pdf")},
        data={"owner_type": "listing", "owner_id": other["listing"]["id"], "kind": "instruction_letter", "visibility": "staff", "supersedes_id": doc1["id"]},
        headers=headers,
    )
    assert cross_owner.status_code == 422

    # bidder sees only their own visible documents
    bidder = await register_bidder(client, full_name="Doc Bidder")
    bidder_id = bidder["bidder"]["id"]
    bdoc = await client.post(
        "/api/v1/admin/documents",
        files={"file": ("receipt.pdf", b"%PDF-1.4 receipt", "application/pdf")},
        data={"owner_type": "bidder", "owner_id": bidder_id, "kind": "other", "visibility": "owner"},
        headers=headers,
    )
    assert bdoc.status_code == 201, bdoc.text
    mine = await client.get("/api/v1/me/documents", headers=auth_header(bidder["access_token"]))
    assert mine.status_code == 200, mine.text
    assert [d["id"] for d in response_data(mine)["items"]] == [response_data(bdoc)["id"]]


async def test_import_batch_reports_bad_rows_and_commits_good_ones(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    base = await make_base(client, headers, with_listing=True)
    yard_id = base["yard_id"]
    consignor_id = base["consignor_id"]

    # existing vehicle + listing so the import flags a duplicate
    existing = await make_base(client, headers, with_listing=True, consignor_id=consignor_id, yard_id=yard_id)
    existing_chassis = existing["listing"]["chassis_number"]
    existing_listing_id = existing["listing"]["id"]

    good1 = unique_chassis("IMP")
    good2 = unique_chassis("IMP")
    bad = unique_chassis("IMP")
    csv_text = "\r\n".join([
        "Chassis No,Reg No,Make,Model,Year,Colour,Value,Reserve,Mileage,Reason,Runs,Ref",
        f"{good1},KDA001A,Toyota,Corolla,2018,White,500000,300000,80000,repossession,starts_drives,REF-001",
        f"{bad},KDB002B,NoSuchMake,Unknown,not-a-year,Blue,abc,100,99999,not_a_reason,weird,REF-002",
        f"{good2},KDC003C,Nissan,Note,2019,Silver,450000,250000,60000,disposal,starts_not_drives,REF-003",
        f"{good1},KDA001A,Toyota,Corolla,2018,White,500000,300000,80000,repossession,starts_drives,REF-004",
        f"{existing_chassis},KDD004D,Toyota,Corolla,2018,White,500000,300000,80000,repossession,starts_drives,REF-005",
    ])
    mapping = {
        "chassis_number": "Chassis No",
        "registration_number": "Reg No",
        "make": "Make",
        "model": "Model",
        "year_of_manufacture": "Year",
        "colour": "Colour",
        "valuation_amount": "Value",
        "reserve_amount": "Reserve",
        "mileage_km": "Mileage",
        "sale_reason": "Reason",
        "runs": "Runs",
        "consignor_reference": "Ref",
    }
    uploaded = await client.post(
        "/api/v1/admin/imports",
        files={"file": ("batch.csv", csv_text.encode("utf-8"), "text/csv")},
        data={"consignor_id": consignor_id, "defaults": json.dumps({"yard_id": yard_id})},
        headers=headers,
    )
    assert uploaded.status_code == 201, uploaded.text
    batch = response_data(uploaded)
    batch_id = batch["id"]
    assert batch["status"] == "mapping" and batch["rows_total"] == 5
    assert batch["column_mapping"] == {"make": "Make", "model": "Model", "colour": "Colour", "runs": "Runs"}  # only exact target-name headers auto-map

    # commit before check is refused
    too_early = await client.post(f"/api/v1/admin/imports/{batch_id}/commit", headers=headers)
    assert too_early.status_code == 409

    mapped = await client.put(
        f"/api/v1/admin/imports/{batch_id}/mapping",
        json={"column_mapping": mapping, "defaults": {"yard_id": yard_id}},
        headers=headers,
    )
    assert mapped.status_code == 200, mapped.text
    bad_target = await client.put(
        f"/api/v1/admin/imports/{batch_id}/mapping",
        json={"column_mapping": {"bogus_field": "Chassis No"}, "defaults": {"yard_id": yard_id}},
        headers=headers,
    )
    assert bad_target.status_code == 422

    checked = await client.post(f"/api/v1/admin/imports/{batch_id}/check", headers=headers)
    assert checked.status_code == 200, checked.text
    checked_body = response_data(checked)
    assert checked_body["status"] == "checked"
    assert checked_body["rows_ready"] == 2
    assert checked_body["rows_error"] == 1
    assert checked_body["rows_duplicate"] == 2
    rows = {r["row_number"]: r for r in checked_body["rows"]}
    assert rows[2]["status"] == "ready"
    assert rows[3]["status"] == "error"
    bad_fields = {e["field"] for e in rows[3]["errors"]}
    assert {"make", "model", "year_of_manufacture", "valuation_amount", "sale_reason", "runs"}.issubset(bad_fields)
    assert rows[4]["status"] == "ready"
    assert rows[5]["status"] == "duplicate"
    assert rows[6]["status"] == "duplicate"
    assert rows[6]["duplicate_of_listing_id"] == existing_listing_id

    committed = await client.post(f"/api/v1/admin/imports/{batch_id}/commit", headers=headers)
    assert committed.status_code == 200, committed.text
    committed_body = response_data(committed)
    assert committed_body["status"] == "imported"
    assert committed_body["imported_by"] == "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1"
    assert len(committed_body["imported_listings"]) == 2
    listing_ids = [item["listing_id"] for item in committed_body["imported_listings"]]
    for listing_id in listing_ids:
        detail = await client.get(f"/api/v1/admin/listings/{listing_id}", headers=headers)
        assert detail.status_code == 200, detail.text
        d = response_data(detail)
        assert d["status"] == "draft"
        assert d["consignor_id"] == consignor_id
        assert d["yard_id"] == yard_id
        assert d["import_row_id"] is not None
        assert d["status_events"][0]["reason"] == "created by import"
    chassis_set = set()
    for listing_id in listing_ids:
        detail = await client.get(f"/api/v1/admin/listings/{listing_id}", headers=headers)
        chassis_set.add(response_data(detail)["chassis_number"])
    assert chassis_set == {good1, good2}

    second_commit = await client.post(f"/api/v1/admin/imports/{batch_id}/commit", headers=headers)
    assert second_commit.status_code == 409

    # rows endpoint paginates/filters
    err_rows = await client.get(f"/api/v1/admin/imports/{batch_id}/rows", params={"status": "imported"}, headers=headers)
    assert err_rows.status_code == 200 and len(response_data(err_rows)["items"]) == 2

    # abandon path on another upload
    other_csv = "chassis_number,make,model\n" + f"{unique_chassis('IMP')},Toyota,Corolla\n"
    upload2 = await client.post(
        "/api/v1/admin/imports",
        files={"file": ("batch2.csv", other_csv.encode("utf-8"), "text/csv")},
        data={"consignor_id": consignor_id, "defaults": json.dumps({"yard_id": yard_id})},
        headers=headers,
    )
    assert upload2.status_code == 201, upload2.text
    batch2 = response_data(upload2)
    assert batch2["column_mapping"]["chassis_number"] == "chassis_number"
    abandoned = await client.post(f"/api/v1/admin/imports/{batch2['id']}/abandon", headers=headers)
    assert abandoned.status_code == 200 and response_data(abandoned)["status"] == "abandoned"


async def test_media_damage_and_condition_items(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    base = await make_base(client, headers, with_listing=True)
    lid = base["listing"]["id"]

    dmg = await client.post(
        f"/api/v1/admin/listings/{lid}/damage-points",
        json={"number": 1, "view": "front", "x_pct": "12.5", "y_pct": "40.0", "label": "Crack", "note": "Small crack"},
        headers=headers,
    )
    assert dmg.status_code == 201, dmg.text
    dmg_id = response_data(dmg)["id"]
    dmg_patch = await client.patch(
        f"/api/v1/admin/damage-points/{dmg_id}",
        json={"note": "Updated note", "row_version": 1},
        headers=headers,
    )
    assert dmg_patch.status_code == 200 and response_data(dmg_patch)["note"] == "Updated note"
    dmg_stale = await client.patch(
        f"/api/v1/admin/damage-points/{dmg_id}",
        json={"note": "Stale", "row_version": 1},
        headers=headers,
    )
    assert dmg_stale.status_code == 409

    cond = await client.post(
        f"/api/v1/admin/listings/{lid}/condition-items",
        json={"kind": "warning", "text": "Check engine light on", "sort_order": 1},
        headers=headers,
    )
    assert cond.status_code == 201, cond.text
    cond_patch = await client.patch(
        f"/api/v1/admin/condition-items/{response_data(cond)['id']}",
        json={"kind": "missing", "text": "Spare wheel missing", "row_version": 1},
        headers=headers,
    )
    assert cond_patch.status_code == 200 and response_data(cond_patch)["kind"] == "missing"

    photo = await upload_photo(client, headers, lid, "front_3_4")
    assert photo.status_code == 201
    media = response_data(photo)
    media_list = await client.get(f"/api/v1/admin/listings/{lid}/media", headers=headers)
    assert media_list.status_code == 200
    assert response_data(media_list)["items"][0]["id"] == media["id"]
    assert response_data(media_list)["items"][0]["exif_stripped"] is True

    detail = await client.get(f"/api/v1/admin/listings/{lid}", headers=headers)
    assert detail.status_code == 200
    body = response_data(detail)
    assert len(body["damage_points"]) == 1
    assert len(body["condition_items"]) == 1
    assert body["damage_points"][0]["note"] == "Updated note"


async def test_consignor_terms_bank_account_approvals_and_deactivation(client):
    admin = await admin_token(client)
    headers = auth_header(admin)
    finance = await make_staff_with_role(client, headers, "finance", "finance")

    base = await make_base(client, headers)
    consignor_id = base["consignor_id"]

    # edit + stale row_version
    stale = await client.patch(
        f"/api/v1/admin/consignors/{consignor_id}",
        json={"contact_name": "New Contact", "row_version": 99},
        headers=headers,
    )
    assert stale.status_code == 409 and response_data(stale)["error"]["code"] == "stale_version"
    edited = await client.patch(
        f"/api/v1/admin/consignors/{consignor_id}",
        json={"contact_name": "New Contact", "row_version": 1},
        headers=headers,
    )
    assert edited.status_code == 200 and response_data(edited)["contact_name"] == "New Contact"

    term = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/commission-terms",
        json={"rate_pct": "7.50", "effective_from": "2026-01-01", "reason": "Initial commission terms"},
        headers=headers,
    )
    assert term.status_code == 201, term.text
    term_body = response_data(term)
    term_id = term_body["commission_term"]["id"]
    term_approval = term_body["approval_request"]["id"]
    assert term_body["commission_term"]["status"] == "pending"
    assert float(term_body["approval_request"]["payload_after"]["rate_pct"]) == 7.5

    # admin cannot approve commission changes; finance can, but not their own request
    denied = await client.post(f"/api/v1/admin/approvals/{term_approval}/approve", json={}, headers=headers)
    assert denied.status_code == 403 and response_data(denied)["error"]["code"] == "self_approval_forbidden"
    approved = await client.post(f"/api/v1/admin/approvals/{term_approval}/approve", json={"note": "ok"}, headers=finance["headers"])
    assert approved.status_code == 200, approved.text
    assert response_data(approved)["status"] == "approved"

    activated = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/commission-terms/{term_id}/activate",
        json={"approval_id": term_approval},
        headers=headers,
    )
    assert activated.status_code == 200, activated.text
    assert response_data(activated)["status"] == "in_force" and response_data(activated)["approval_id"] == term_approval

    # a new term replaces the old one after its own approval
    term2 = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/commission-terms",
        json={"rate_pct": "8.25", "effective_from": "2026-06-01", "reason": "Revised commission terms"},
        headers=headers,
    )
    assert term2.status_code == 201, term2.text
    term2_id = response_data(term2)["commission_term"]["id"]
    term2_approval = response_data(term2)["approval_request"]["id"]
    assert (await client.post(f"/api/v1/admin/approvals/{term2_approval}/approve", json={}, headers=finance["headers"])).status_code == 200
    activated2 = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/commission-terms/{term2_id}/activate",
        json={"approval_id": term2_approval},
        headers=headers,
    )
    assert activated2.status_code == 200, activated2.text
    assert response_data(activated2)["status"] == "in_force"
    terms = await client.get(f"/api/v1/admin/consignors/{consignor_id}/commission-terms", headers=headers)
    statuses = {t["id"]: t["status"] for t in response_data(terms)["items"]}
    assert statuses[term_id] == "superseded" and statuses[term2_id] == "in_force"

    # bank account requires a letter document, is encrypted and needs approval
    no_letter = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/bank-accounts",
        json={"bank_name": "Equity Bank", "account_name": "Consignor Ltd", "account_number": "1234567890", "reason": "Payout account"},
        headers=headers,
    )
    assert no_letter.status_code == 422

    letter = await client.post(
        "/api/v1/admin/documents",
        files={"file": ("bank-letter.pdf", b"%PDF-1.4 bank letter", "application/pdf")},
        data={"owner_type": "consignor", "owner_id": consignor_id, "kind": "instruction_letter", "visibility": "staff"},
        headers=headers,
    )
    assert letter.status_code == 201, letter.text
    letter_id = response_data(letter)["id"]

    bank = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/bank-accounts",
        json={
            "bank_name": "Equity Bank",
            "branch": "Westlands",
            "account_name": "Consignor Ltd",
            "account_number": "1234567890",
            "letter_document_id": letter_id,
            "reason": "Payout account",
        },
        headers=headers,
    )
    assert bank.status_code == 201, bank.text
    bank_body = response_data(bank)
    account = bank_body["bank_account"]
    bank_id = account["id"]
    bank_approval = bank_body["approval_request"]["id"]
    assert account["account_last4"] == "7890"
    assert account["status"] == "pending"
    assert "account_number_enc" not in account
    assert "1234567890" not in json.dumps(bank_body)

    city = await client.post(f"/api/v1/admin/approvals/{bank_approval}/approve", json={}, headers=finance["headers"])
    assert city.status_code == 200, city.text
    act_bank = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/bank-accounts/{bank_id}/activate",
        json={"approval_id": bank_approval},
        headers=headers,
    )
    assert act_bank.status_code == 200, act_bank.text
    assert response_data(act_bank)["status"] == "in_force"

    detail = await client.get(f"/api/v1/admin/consignors/{consignor_id}", headers=headers)
    assert detail.status_code == 200
    assert all("account_number_enc" not in b for b in response_data(detail)["bank_accounts"])

    from app.core.security import decrypt_field
    from tests.utils import owner_conn

    conn = await owner_conn()
    try:
        row = await conn.fetchrow("SELECT account_number_enc FROM lb.consignor_bank_accounts WHERE id = $1", bank_id)
        enc = bytes(row["account_number_enc"])
        assert b"1234567890" not in enc
        assert decrypt_field(enc) == "1234567890"
    finally:
        await conn.close()

    # deactivated consignor cannot receive new listings or terms
    deactivated = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/deactivate",
        json={"reason": "No longer trading"},
        headers=headers,
    )
    assert deactivated.status_code == 200, deactivated.text
    assert response_data(deactivated)["status"] == "deactivated"
    again = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/deactivate",
        json={"reason": "Again"},
        headers=headers,
    )
    assert again.status_code == 409

    vehicle = await make_base(client, headers)
    rejected_listing = await client.post(
        "/api/v1/admin/listings",
        json={"vehicle_id": vehicle["vehicle_id"], "consignor_id": consignor_id, "yard_id": base["yard_id"]},
        headers=headers,
    )
    assert rejected_listing.status_code == 422, rejected_listing.text
    assert response_data(rejected_listing)["error"]["code"] == "invalid_value"
    rejected_term = await client.post(
        f"/api/v1/admin/consignors/{consignor_id}/commission-terms",
        json={"rate_pct": "5.00", "effective_from": "2026-09-01", "reason": "Another change"},
        headers=headers,
    )
    assert rejected_term.status_code == 422
