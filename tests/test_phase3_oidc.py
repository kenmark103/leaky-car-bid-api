from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.oidc import validate_staff_token


@pytest.mark.asyncio
async def test_staff_oidc_token_validates_issuer_audience_signature_and_expiry(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key())
    monkeypatch.setattr("app.core.oidc._jwks", lambda _url: _async_value({"keys": [{**__import__('json').loads(public_jwk), "kid": "test-key"}]}))
    settings = Settings(
        DATABASE_URL_APP="postgresql://app",
        DATABASE_URL_BACKOFFICE="postgresql://backoffice",
        DATABASE_URL_WORKER="postgresql://worker",
        DATABASE_URL_REPORTING="postgresql://reporting",
        DATABASE_URL_AUDITOR="postgresql://auditor",
        DATABASE_URL_OWNER="postgresql://owner",
        JWT_SECRET="x" * 32,
        FIELD_ENCRYPTION_KEY="x" * 32,
        MPESA_CONSUMER_KEY="x",
        MPESA_CONSUMER_SECRET="x",
        MPESA_SHORTCODE="x",
        MPESA_PASSKEY="x",
        MPESA_CALLBACK_URL="http://localhost/callback",
        MPESA_CALLBACK_SECRET="x",
        SMS_API_KEY="x",
        KEYCLOAK_STAFF_ISSUER="https://kc.test/realms/staff",
        KEYCLOAK_STAFF_AUDIENCE="backoffice-api",
        KEYCLOAK_STAFF_JWKS_URL="https://kc.test/realms/staff/certs",
    )
    token = jwt.encode(
        {
            "iss": settings.KEYCLOAK_STAFF_ISSUER,
            "sub": "staff-subject",
            "aud": settings.KEYCLOAK_STAFF_AUDIENCE,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    claims = await validate_staff_token(token, settings)
    assert claims["sub"] == "staff-subject"

    wrong_issuer = jwt.encode(
        {"iss": "https://wrong.example/realm", "sub": "staff-subject", "aud": settings.KEYCLOAK_STAFF_AUDIENCE, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    with pytest.raises(DomainError):
        await validate_staff_token(wrong_issuer, settings)

    expired = jwt.encode(
        {"iss": settings.KEYCLOAK_STAFF_ISSUER, "sub": "staff-subject", "aud": settings.KEYCLOAK_STAFF_AUDIENCE, "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    with pytest.raises(DomainError):
        await validate_staff_token(expired, settings)


async def _async_value(value):
    return value


def test_production_rejects_unconfigured_keycloak_sms_flow():
    settings = Settings(
        ENV="prod",
        DATABASE_URL_APP="postgresql://app",
        DATABASE_URL_BACKOFFICE="postgresql://backoffice",
        DATABASE_URL_WORKER="postgresql://worker",
        DATABASE_URL_REPORTING="postgresql://reporting",
        DATABASE_URL_AUDITOR="postgresql://auditor",
        DATABASE_URL_OWNER="postgresql://owner",
        JWT_SECRET="x" * 32,
        FIELD_ENCRYPTION_KEY="x" * 32,
        MPESA_CONSUMER_KEY="real-key",
        MPESA_CONSUMER_SECRET="real-secret",
        MPESA_SHORTCODE="123",
        MPESA_PASSKEY="real-pass",
        MPESA_CALLBACK_URL="https://api.test/callback",
        MPESA_CALLBACK_SECRET="real-callback",
        SMS_API_KEY="real-sms",
        SMS_PROVIDER="fake",
        MPESA_MODE="real",
        STORAGE_BACKEND="s3",
        KEYCLOAK_BIDDER_PHONE_ENABLED=True,
    )
    with pytest.raises(RuntimeError, match="SMS_PROVIDER must be africastalking"):
        settings.validate_runtime()
