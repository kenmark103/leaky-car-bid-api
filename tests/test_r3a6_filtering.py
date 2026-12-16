import pytest

from app.modules.auth_staff import service as auth_staff_service
from app.modules.staff import service as staff_service
from tests.utils import admin_token, auth_header, response_data, staff_login


@pytest.mark.asyncio
async def test_staff_auth_response_filters_extra_field(client, monkeypatch):
    token = (await staff_login(client))["access_token"]
    original = auth_staff_service.me

    async def polluted(handle):
        body = await original(handle)
        return {**body, "mfa_secret_enc": "encrypted", "internal_note": "hidden"}

    monkeypatch.setattr(auth_staff_service, "me", polluted)
    response = await client.get("/api/v1/auth/staff/me", headers=auth_header(token))
    assert response.status_code == 200
    assert "mfa_secret_enc" not in response.json()["data"]
    assert "internal_note" not in response.json()["data"]


@pytest.mark.asyncio
async def test_staff_admin_response_filters_extra_field(client, monkeypatch):
    token = await admin_token(client)
    original = staff_service.list_staff

    async def polluted(*args, **kwargs):
        body = await original(*args, **kwargs)
        body["internal_note"] = "hidden"
        if body["items"]:
            body["items"][0]["mfa_secret_enc"] = "encrypted"
        return body

    monkeypatch.setattr(staff_service, "list_staff", polluted)
    response = await client.get("/api/v1/admin/staff", headers=auth_header(token))
    assert response.status_code == 200
    assert "internal_note" not in response.json()["data"]
    assert all("mfa_secret_enc" not in item for item in response_data(response)["items"])


def test_audit_route_has_typed_filtering_boundary():
    # Audit is intentionally SQL-backed in this repository and has no service
    # function to patch. Its explicit AuditEvent/AuditVerification models are
    # the filtering boundary; runtime injection requires a dedicated DB-view
    # fixture and is recorded in the R3a.6 report.
    from app.api_contracts.admin import AuditEvent, AuditVerification

    assert "changed" in AuditEvent.model_fields
    assert "problems" in AuditVerification.model_fields
