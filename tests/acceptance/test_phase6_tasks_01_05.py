import uuid

import pytest

from app.core import deps
from app.core.config import get_settings
from tests.utils import auth_header, owner_conn, response_data

pytestmark = pytest.mark.acceptance


async def test_phase6_mock_keycloak_onboarding_is_retry_safe(client, monkeypatch):
    subject = f"mock-phase6-{uuid.uuid4()}"
    mobile = "+2547" + uuid.uuid4().hex[:8]
    terms_id = "33333333-3333-3333-3333-333333333331"

    async def fake_bidder_token(token, settings):
        return {
            "iss": "http://mock-keycloak/realms/leakeybid-bidder",
            "sub": subject,
            "phone_number": mobile,
            "phone_number_verified": True,
            "aud": settings.KEYCLOAK_BIDDER_AUDIENCE or "leakeybid-marketplace",
        }

    settings = get_settings()
    previous = settings.KEYCLOAK_BIDDER_AUTH_ENABLED
    settings.KEYCLOAK_BIDDER_AUTH_ENABLED = True
    monkeypatch.setattr(deps, "validate_bidder_token", fake_bidder_token)
    try:
        payload = {
            "kind": "individual",
            "full_name": "Mock Phase Six Bidder",
            "email": f"{subject}@example.test",
            "displayed_terms_version_id": terms_id,
            "accept_terms_version_id": terms_id,
        }
        headers = auth_header("mock-keycloak-token")
        first = await client.post("/api/v1/me/onboarding", json=payload, headers=headers)
        assert first.status_code == 200, first.text
        first_profile = response_data(first)

        retry = await client.post("/api/v1/me/onboarding", json=payload, headers=headers)
        assert retry.status_code == 200, retry.text
        retry_profile = response_data(retry)
        assert retry_profile["id"] == first_profile["id"]
        assert retry_profile["mobile_e164"] == mobile
        assert retry_profile["onboarding_step"] == "complete"

        conn = await owner_conn()
        try:
            count = await conn.fetchval(
                "SELECT count(*) FROM lb.bidders WHERE oidc_issuer = $1 AND oidc_subject = $2",
                "http://mock-keycloak/realms/leakeybid-bidder",
                subject,
            )
            acceptances = await conn.fetchval(
                "SELECT count(*) FROM lb.terms_acceptances WHERE bidder_id = $1 AND terms_version_id = $2",
                uuid.UUID(first_profile["id"]),
                uuid.UUID(terms_id),
            )
            assert count == 1
            assert acceptances == 1
        finally:
            await conn.close()
    finally:
        settings.KEYCLOAK_BIDDER_AUTH_ENABLED = previous


async def test_phase6_mock_terms_change_is_refused(client, monkeypatch):
    subject = f"mock-phase6-terms-{uuid.uuid4()}"

    async def fake_bidder_token(token, settings):
        return {
            "iss": "http://mock-keycloak/realms/leakeybid-bidder",
            "sub": subject,
            "phone_number": "+2547" + uuid.uuid4().hex[:8],
            "phone_number_verified": True,
        }

    settings = get_settings()
    previous = settings.KEYCLOAK_BIDDER_AUTH_ENABLED
    settings.KEYCLOAK_BIDDER_AUTH_ENABLED = True
    monkeypatch.setattr(deps, "validate_bidder_token", fake_bidder_token)
    try:
        response = await client.post(
            "/api/v1/me/onboarding",
            json={
                "kind": "individual",
                "full_name": "Unseen Terms Bidder",
                "displayed_terms_version_id": "00000000-0000-0000-0000-000000000001",
                "accept_terms_version_id": "00000000-0000-0000-0000-000000000001",
            },
            headers=auth_header("mock-keycloak-token"),
        )
        assert response.status_code == 409
        assert response_data(response)["error"]["code"] in {"onboarding_conflict", "terms_changed"}
    finally:
        settings.KEYCLOAK_BIDDER_AUTH_ENABLED = previous
