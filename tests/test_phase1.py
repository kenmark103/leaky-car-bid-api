from tests.utils import (
    admin_token,
    auth_header,
    register_bidder,
    response_data,
    staff_login,
    unique_email,
    unique_mobile,
)


async def test_bidder_register_otp_token_refresh_logout(client):
    mobile = unique_mobile()
    reg = await client.post(
        "/api/v1/auth/bidder/register",
        json={
            "kind": "individual",
            "full_name": "Alice Bidder",
            "email": unique_email("alice"),
            "mobile_e164": mobile,
            "id_type": "national_id",
            "id_number": "12345678",
            "id_country": "KE",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = response_data(reg)
    assert reg_body["otp_challenge_id"] and reg_body["dev_code"]
    assert "secret" not in reg_body and "otp" not in reg_body
    assert "id_number_enc" not in reg.text and "id_number_hash" not in reg.text

    bad = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={"otp_challenge_id": reg_body["otp_challenge_id"], "mobile_e164": mobile, "code": "000000"},
    )
    assert bad.status_code == 422
    assert response_data(bad)["error"]["code"] == "invalid_otp"

    verified = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={"otp_challenge_id": reg_body["otp_challenge_id"], "mobile_e164": mobile, "code": reg_body["dev_code"], "device_id": "d1"},
    )
    assert verified.status_code == 200, verified.text
    tokens = response_data(verified)
    assert set(tokens) == {"access_token", "refresh_token", "token_type", "expires_in", "bidder"}
    assert "secret" not in tokens and "id_number_enc" not in tokens and "id_number_hash" not in tokens
    assert tokens["bidder"]["mobile_verified_at"] is not None
    assert tokens["bidder"]["status"] == "active"

    reused = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={"otp_challenge_id": reg_body["otp_challenge_id"], "mobile_e164": mobile, "code": reg_body["dev_code"]},
    )
    assert reused.status_code == 409

    me = await client.get("/api/v1/me/profile", headers=auth_header(tokens["access_token"]))
    assert me.status_code == 200
    assert response_data(me)["bidder_number"] == tokens["bidder"]["bidder_number"]
    assert "id_number_hash" not in me.text and "id_number_enc" not in me.text

    refreshed = await client.post("/api/v1/auth/bidder/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    new_access = response_data(refreshed)["access_token"]
    old_refresh = await client.post("/api/v1/auth/bidder/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert old_refresh.status_code == 401

    out = await client.post("/api/v1/auth/bidder/logout", json={}, headers=auth_header(new_access))
    assert out.status_code == 200
    after = await client.get("/api/v1/me/profile", headers=auth_header(new_access))
    assert after.status_code == 401

    # every login requires an OTP
    req = await client.post("/api/v1/auth/bidder/otp/request", json={"mobile_e164": mobile})
    assert req.status_code == 200 and response_data(req)["dev_code"]
    # an OTP issued for one mobile cannot be verified against another bidder's mobile
    other = await client.post("/api/v1/auth/bidder/otp/request", json={"mobile_e164": mobile})
    mismatch = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={"otp_challenge_id": response_data(req)["otp_challenge_id"], "mobile_e164": "+254799999999", "code": response_data(req)["dev_code"]},
    )
    assert mismatch.status_code == 422
    login = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={"otp_challenge_id": response_data(other)["otp_challenge_id"], "mobile_e164": mobile, "code": response_data(other)["dev_code"]},
    )
    assert login.status_code == 200

    devices = await client.get("/api/v1/me/devices", headers=auth_header(response_data(login)["access_token"]))
    assert devices.status_code == 200 and len(response_data(devices)["items"]) >= 1
    assert "device_hash" not in devices.text


async def test_suspended_bidder_is_refused(client):
    bidder = await register_bidder(client, full_name="Suspended Sam")
    token = bidder["access_token"]
    admin = await admin_token(client)
    resp = await client.post(
        f"/api/v1/admin/bidders/{bidder['bidder']['id']}/suspend",
        json={"reason": "failed checks"},
        headers=auth_header(admin),
    )
    assert resp.status_code == 200 and response_data(resp)["status"] == "suspended"
    assert "id_number_hash" not in resp.text and "id_number_enc" not in resp.text

    me = await client.get("/api/v1/me/profile", headers=auth_header(token))
    assert me.status_code == 403
    assert response_data(me)["error"]["code"] == "bidder_suspended"
    otp = await client.post("/api/v1/auth/bidder/otp/request", json={"mobile_e164": bidder["bidder"]["mobile_e164"]})
    assert otp.status_code == 403

    rein = await client.post(
        f"/api/v1/admin/bidders/{bidder['bidder']['id']}/reinstate",
        json={"reason": "cleared"},
        headers=auth_header(admin),
    )
    assert rein.status_code == 200 and response_data(rein)["status"] == "active"


async def test_staff_invite_activate_login_and_permission_denied(client):
    admin = await admin_token(client)
    email = unique_email("yard")
    mobile = unique_mobile()
    invited = await client.post(
        "/api/v1/admin/staff",
        json={"full_name": "Yard Clerk", "email": email, "mobile_e164": mobile},
        headers=auth_header(admin),
    )
    assert invited.status_code == 201, invited.text
    staff = response_data(invited)
    assert staff["status"] == "invited" and staff["invite_token"]
    assert "invite_token_hash" not in invited.text

    # cannot sign in before activation
    early = await client.post("/api/v1/auth/staff/login", json={"email": email})
    assert early.status_code == 403

    activated = await client.post("/api/v1/auth/staff/activate", json={"invite_token": staff["invite_token"]})
    assert activated.status_code == 200 and response_data(activated)["status"] == "active"
    reused = await client.post("/api/v1/auth/staff/activate", json={"invite_token": staff["invite_token"]})
    assert reused.status_code == 400

    granted = await client.post(
        f"/api/v1/admin/staff/{staff['id']}/roles",
        json={"role_code": "yard_clerk", "reason": "yard duties"},
        headers=auth_header(admin),
    )
    assert granted.status_code == 201, granted.text

    login = await staff_login(client, email)
    token = login["access_token"]
    assert "yard_clerk" in login["staff"]["roles"]
    assert "staff.manage" not in login["staff"]["permissions"]

    denied = await client.get("/api/v1/admin/staff", headers=auth_header(token))
    assert denied.status_code == 403
    assert response_data(denied)["error"]["code"] == "forbidden"

    me = await client.get("/api/v1/auth/staff/me", headers=auth_header(token))
    assert me.status_code == 200 and response_data(me)["email"] == email

    sessions = await client.get("/api/v1/auth/staff/sessions", headers=auth_header(token))
    assert sessions.status_code == 200 and any(s["current"] for s in response_data(sessions)["items"])
    sid = login["access_token"]  # token itself is not the session id; use list
    current_sid = next(s["id"] for s in response_data(sessions)["items"] if s["current"])
    revoked = await client.post(f"/api/v1/auth/staff/sessions/{current_sid}/revoke", headers=auth_header(token))
    assert revoked.status_code == 200
    after = await client.get("/api/v1/auth/staff/me", headers=auth_header(token))
    assert after.status_code == 401


async def test_role_grant_requiring_approval_is_refused_without_it(client):
    admin = await admin_token(client)
    email = unique_email("finance")
    invited = await client.post(
        "/api/v1/admin/staff",
        json={"full_name": "Would-be Finance", "email": email, "mobile_e164": unique_mobile()},
        headers=auth_header(admin),
    )
    assert invited.status_code == 201
    staff_id = response_data(invited)["id"]
    refused = await client.post(
        f"/api/v1/admin/staff/{staff_id}/roles",
        json={"role_code": "admin", "reason": "second administrator"},
        headers=auth_header(admin),
    )
    assert refused.status_code == 409, refused.text
    assert response_data(refused)["error"]["code"] == "approval_required"


async def test_admin_bidder_correct_close_and_data_requests(client):
    bidder = await register_bidder(client, full_name="Correction Case")
    bidder_id = bidder["bidder"]["id"]
    admin = await admin_token(client)
    corrected = await client.post(
        f"/api/v1/admin/bidders/{bidder_id}/correct",
        json={"full_name": "Corrected Name", "email": unique_email("corrected"), "id_number": "99887766", "reason": "typo"},
        headers=auth_header(admin),
    )
    assert corrected.status_code == 200, corrected.text
    body = response_data(corrected)
    assert body["full_name"] == "Corrected Name" and body["id_last4"] == "7766"
    assert "id_number_enc" not in corrected.text and "id_number_hash" not in corrected.text

    found = await client.get("/api/v1/admin/bidders", params={"q": "Corrected Name"}, headers=auth_header(admin))
    assert found.status_code == 200 and any(b["id"] == bidder_id for b in response_data(found)["items"])

    req = await client.post(
        "/api/v1/me/data-requests",
        json={"type": "access", "details": "Please send my data"},
        headers=auth_header(bidder["access_token"]),
    )
    assert req.status_code == 201 and response_data(req)["status"] == "open"
    resolved = await client.post(
        f"/api/v1/admin/data-requests/{response_data(req)['id']}/resolve",
        json={"status": "done", "outcome_note": "Export prepared"},
        headers=auth_header(admin),
    )
    assert resolved.status_code == 200 and response_data(resolved)["status"] == "done"

    closed = await client.post(
        f"/api/v1/admin/bidders/{bidder_id}/close",
        json={"reason": "customer request"},
        headers=auth_header(admin),
    )
    assert closed.status_code == 200 and response_data(closed)["status"] == "closed"
    me = await client.get("/api/v1/me/profile", headers=auth_header(bidder["access_token"]))
    assert me.status_code == 403 and response_data(me)["error"]["code"] == "bidder_closed"
