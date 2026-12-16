import pytest

from app.core.config import Settings


def _settings(**overrides):
    values = {
        "DATABASE_URL_APP": "postgresql+asyncpg://app:pw@db/app",
        "DATABASE_URL_BACKOFFICE": "postgresql+asyncpg://backoffice:pw@db/app",
        "DATABASE_URL_WORKER": "postgresql+asyncpg://worker:pw@db/app",
        "DATABASE_URL_REPORTING": "postgresql+asyncpg://reporting:pw@db/app",
        "DATABASE_URL_AUDITOR": "postgresql+asyncpg://auditor:pw@db/app",
        "DATABASE_URL_OWNER": "postgresql+asyncpg://owner:pw@db/app",
        "JWT_SECRET": "real-jwt-secret-value-1234567890",
        "FIELD_ENCRYPTION_KEY": "real-field-encryption-key",
        "MPESA_CONSUMER_KEY": "real-mpesa-consumer-key",
        "MPESA_CONSUMER_SECRET": "real-mpesa-consumer-secret",
        "MPESA_PASSKEY": "real-mpesa-passkey",
        "MPESA_CALLBACK_SECRET": "real-mpesa-callback-secret",
        "SMS_API_KEY": "real-sms-api-key",
        "MPESA_MODE": "daraja",
        "SMS_PROVIDER": "africas_talking",
        "STORAGE_BACKEND": "s3",
        "ENV": "production",
    }
    values.update(overrides)
    return Settings(**values)


def test_development_configuration_is_allowed_for_local_work():
    Settings(
        ENV="dev",
        DATABASE_URL_APP="postgresql+asyncpg://app:pw@db/app",
        DATABASE_URL_BACKOFFICE="postgresql+asyncpg://backoffice:pw@db/app",
        DATABASE_URL_WORKER="postgresql+asyncpg://worker:pw@db/app",
        DATABASE_URL_REPORTING="postgresql+asyncpg://reporting:pw@db/app",
        DATABASE_URL_AUDITOR="postgresql+asyncpg://auditor:pw@db/app",
        DATABASE_URL_OWNER="postgresql+asyncpg://owner:pw@db/app",
        JWT_SECRET="dev-jwt-secret",
        FIELD_ENCRYPTION_KEY="dev-field-key",
        MPESA_CONSUMER_KEY="fake-consumer-key",
        MPESA_CONSUMER_SECRET="fake-consumer-secret",
        MPESA_PASSKEY="fake-passkey",
        MPESA_CALLBACK_SECRET="fake-callback-secret",
        SMS_API_KEY="fake-sms-key",
    ).validate_runtime()


@pytest.mark.parametrize(
    "field,value",
    [
        ("MPESA_MODE", "fake"),
        ("SMS_PROVIDER", "fake"),
        ("STORAGE_BACKEND", "local"),
        ("JWT_SECRET", "dev-jwt-secret"),
        ("SMS_API_KEY", "fake-sms-key"),
    ],
)
def test_production_rejects_development_configuration(field, value):
    with pytest.raises(RuntimeError, match="Invalid production configuration"):
        _settings(**{field: value}).validate_runtime()


def test_enabled_keycloak_requires_trusted_issuers():
    with pytest.raises(RuntimeError, match="KEYCLOAK_STAFF_ISSUER"):
        _settings(KEYCLOAK_ENABLED=True).validate_runtime()
