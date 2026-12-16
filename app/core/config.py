from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=True)

    ENV: str = "dev"
    LB_DB_HOST: str = "localhost"
    LB_DB_NAME: str = "leakeybid"

    DATABASE_URL_APP: str
    DATABASE_URL_BACKOFFICE: str
    DATABASE_URL_WORKER: str
    DATABASE_URL_REPORTING: str
    DATABASE_URL_AUDITOR: str
    DATABASE_URL_OWNER: str

    JWT_SECRET: str
    JWT_ACCESS_MINUTES: int = 15
    JWT_REFRESH_DAYS: int = 30
    FIELD_ENCRYPTION_KEY: str

    CORS_ORIGINS: str = "http://localhost:3000"
    KEYCLOAK_ENABLED: bool = False
    KEYCLOAK_STAFF_ISSUER: str = ""
    KEYCLOAK_BIDDER_ISSUER: str = ""
    KEYCLOAK_STAFF_CLIENT_ID: str = "leakeybid-backoffice"
    KEYCLOAK_BIDDER_CLIENT_ID: str = "leakeybid-marketplace"
    KEYCLOAK_BIDDER_REALM: str = "leakeybid-bidder"
    KEYCLOAK_BIDDER_AUDIENCE: str = ""
    KEYCLOAK_BIDDER_JWKS_URL: str = ""
    KEYCLOAK_BIDDER_AUTH_ENABLED: bool = False
    KEYCLOAK_BIDDER_PHONE_ENABLED: bool = False
    KEYCLOAK_BIDDER_SUPPORTED_COUNTRIES: str = ""
    KEYCLOAK_BIDDER_OTP_TTL_SECONDS: int | None = None
    KEYCLOAK_BIDDER_OTP_RESEND_COOLDOWN_SECONDS: int | None = None
    KEYCLOAK_BIDDER_OTP_MAX_ATTEMPTS: int | None = None
    KEYCLOAK_BIDDER_RECOVERY_POLICY: str = ""
    KEYCLOAK_STAFF_AUDIENCE: str = ""
    KEYCLOAK_STAFF_JWKS_URL: str = ""
    LEGACY_STAFF_AUTH_ENABLED: bool = True
    ENTRA_TENANT_ID: str = ""
    ENTRA_CLIENT_ID: str = ""
    ENTRA_CLIENT_SECRET: str = ""
    MPESA_MODE: str = "fake"
    MPESA_CONSUMER_KEY: str
    MPESA_CONSUMER_SECRET: str
    MPESA_SHORTCODE: str
    MPESA_PASSKEY: str
    MPESA_CALLBACK_URL: str
    MPESA_CALLBACK_SECRET: str
    MPESA_B2C_SHORTCODE: str = "600000"

    SMS_PROVIDER: str = "fake"
    SMS_API_KEY: str
    SMS_SENDER_ID: str = "LEAKEYBID"
    AFRICASTALKING_BASE_URL: str = ""
    AFRICASTALKING_ENV: str = "sandbox"
    AFRICASTALKING_USERNAME: str = ""
    AFRICASTALKING_API_KEY: str = ""
    AFRICASTALKING_SENDER_ID: str = ""
    AFRICASTALKING_CALLBACK_URL: str = ""

    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_DIR: str = "/tmp/leakeybid_storage"

    WORKER_INTERVAL_SECONDS: int = 5
    PAYMENT_DISPATCH_STUCK_SECONDS: int = 300
    SSE_HEARTBEAT_SECONDS: int = 15
    RATE_LIMIT_ENABLED: bool = True
    MAX_UPLOAD_BYTES: int = 10485760

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_dev(self) -> bool:
        return self.ENV.lower() in ("dev", "development", "test")

    def validate_runtime(self) -> None:
        """Reject development integrations and placeholder secrets in production."""
        if self.ENV.lower() not in {"prod", "production"}:
            return

        failures: list[str] = []
        if self.MPESA_MODE.lower() == "fake":
            failures.append("MPESA_MODE must not be fake")
        if self.SMS_PROVIDER.lower() == "fake":
            failures.append("SMS_PROVIDER must not be fake")
        if self.STORAGE_BACKEND.lower() == "local":
            failures.append("STORAGE_BACKEND must not be local")

        placeholder_markers = ("dev-", "fake-", "change-me", "leakeybid_", "SlIH1vGvQ")
        secret_values = {
            "JWT_SECRET": self.JWT_SECRET,
            "FIELD_ENCRYPTION_KEY": self.FIELD_ENCRYPTION_KEY,
            "MPESA_CONSUMER_KEY": self.MPESA_CONSUMER_KEY,
            "MPESA_CONSUMER_SECRET": self.MPESA_CONSUMER_SECRET,
            "MPESA_PASSKEY": self.MPESA_PASSKEY,
            "MPESA_CALLBACK_SECRET": self.MPESA_CALLBACK_SECRET,
            "SMS_API_KEY": self.SMS_API_KEY,
        }
        for name, value in secret_values.items():
            if any(marker.lower() in value.lower() for marker in placeholder_markers):
                failures.append(f"{name} contains a development placeholder")

        if self.KEYCLOAK_ENABLED:
            if not self.KEYCLOAK_STAFF_ISSUER:
                failures.append("KEYCLOAK_STAFF_ISSUER is required when Keycloak is enabled")
            if not self.KEYCLOAK_BIDDER_ISSUER:
                failures.append("KEYCLOAK_BIDDER_ISSUER is required when Keycloak is enabled")
            if not self.KEYCLOAK_STAFF_AUDIENCE:
                failures.append("KEYCLOAK_STAFF_AUDIENCE is required when Keycloak is enabled")
            if not self.KEYCLOAK_STAFF_JWKS_URL:
                failures.append("KEYCLOAK_STAFF_JWKS_URL is required when Keycloak is enabled")
            if self.LEGACY_STAFF_AUTH_ENABLED:
                failures.append("LEGACY_STAFF_AUTH_ENABLED must be false when Keycloak is enabled")
        if self.KEYCLOAK_BIDDER_PHONE_ENABLED:
            if self.SMS_PROVIDER.lower() != "africastalking":
                failures.append("SMS_PROVIDER must be africastalking when Keycloak bidder phone flow is enabled")
            for name, value in {
                "AFRICASTALKING_USERNAME": self.AFRICASTALKING_USERNAME,
                "AFRICASTALKING_API_KEY": self.AFRICASTALKING_API_KEY,
                "AFRICASTALKING_SENDER_ID": self.AFRICASTALKING_SENDER_ID,
                "AFRICASTALKING_CALLBACK_URL": self.AFRICASTALKING_CALLBACK_URL,
            }.items():
                if not value:
                    failures.append(f"{name} is required when Keycloak bidder phone flow is enabled")
            for name, value in {
                "KEYCLOAK_BIDDER_SUPPORTED_COUNTRIES": self.KEYCLOAK_BIDDER_SUPPORTED_COUNTRIES,
                "KEYCLOAK_BIDDER_OTP_TTL_SECONDS": self.KEYCLOAK_BIDDER_OTP_TTL_SECONDS,
                "KEYCLOAK_BIDDER_OTP_RESEND_COOLDOWN_SECONDS": self.KEYCLOAK_BIDDER_OTP_RESEND_COOLDOWN_SECONDS,
                "KEYCLOAK_BIDDER_OTP_MAX_ATTEMPTS": self.KEYCLOAK_BIDDER_OTP_MAX_ATTEMPTS,
                "KEYCLOAK_BIDDER_RECOVERY_POLICY": self.KEYCLOAK_BIDDER_RECOVERY_POLICY,
            }.items():
                if not value:
                    failures.append(f"{name} is required when Keycloak bidder phone flow is enabled")
        if self.KEYCLOAK_BIDDER_AUTH_ENABLED:
            for name, value in {
                "KEYCLOAK_BIDDER_ISSUER": self.KEYCLOAK_BIDDER_ISSUER,
                "KEYCLOAK_BIDDER_AUDIENCE": self.KEYCLOAK_BIDDER_AUDIENCE,
                "KEYCLOAK_BIDDER_JWKS_URL": self.KEYCLOAK_BIDDER_JWKS_URL,
            }.items():
                if not value:
                    failures.append(f"{name} is required when Keycloak bidder auth is enabled")

        if failures:
            raise RuntimeError("Invalid production configuration: " + "; ".join(failures))


@lru_cache
def get_settings() -> Settings:
    return Settings()
