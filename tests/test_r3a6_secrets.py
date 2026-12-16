import os
import re

import pytest

from app.core.config import get_settings
from app.integrations.sms import get_sms
from tests.utils import (
    admin_token,
    auth_header,
    response_data,
    staff_login,
    unique_email,
    unique_mobile,
)


def _keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _keys(child)


@pytest.mark.asyncio
async def test_staff_runtime_secret_exposure_and_envelopes(client):
    admin = await admin_token(client)
    login_body = await staff_login(client)
    staff_token = login_body["access_token"]
    staff_headers = auth_header(staff_token)
    staff_id = login_body["staff"]["id"]

    enrolled = await client.post("/api/v1/auth/staff/mfa/enroll", headers=staff_headers)
    assert enrolled.status_code == 200, enrolled.text
    enrolled_body = response_data(enrolled)
    assert enrolled_body["secret"]

    me = await client.get("/api/v1/auth/staff/me", headers=staff_headers)
    sessions = await client.get("/api/v1/auth/staff/sessions", headers=staff_headers)
    listed = await client.get("/api/v1/admin/staff", headers=auth_header(admin))
    detail = await client.get(f"/api/v1/admin/staff/{staff_id}", headers=auth_header(admin))
    for response in (me, sessions, listed, detail):
        assert response.status_code == 200, response.text
        assert "secret" not in set(_keys(response.json()))
        assert "mfa_secret_enc" not in set(_keys(response.json()))

    started = await client.post("/api/v1/auth/staff/login", json={"email": "admin@leakeybid.test"})
    assert started.status_code == 200
    assert "dev_code" not in set(_keys(started.json()))
    code = re.search(r"code is (\d+)", getattr(get_sms(), "messages", [])[-1]["text"]).group(1)
    verified = await client.post(
        "/api/v1/auth/staff/login/verify",
        json={"challenge_token": response_data(started)["challenge_token"], "code": code},
    )
    assert verified.status_code in {200, 401}, verified.text
    assert "dev_code" not in set(_keys(verified.json()))
    for response in (enrolled, me, sessions, listed, detail, started, verified):
        keys = set(_keys(response.json()))
        assert not {"mfa_secret_enc", "refresh_token_hash", "invite_token_hash"} & keys


@pytest.mark.asyncio
async def test_invite_token_is_gated_by_production_setting(client, monkeypatch):
    admin = await admin_token(client)
    monkeypatch.setenv("ENV", "production")
    get_settings.cache_clear()
    try:
        invited = await client.post(
            "/api/v1/admin/staff",
            json={"full_name": "Production Invite", "email": unique_email("prodinvite"), "mobile_e164": unique_mobile()},
            headers=auth_header(admin),
        )
        assert invited.status_code == 201, invited.text
        # The service removes the token in production, but the optional DTO
        # currently serializes the absent value as JSON null.
        assert response_data(invited).get("invite_token") is None
    finally:
        monkeypatch.delenv("ENV", raising=False)
        get_settings.cache_clear()
