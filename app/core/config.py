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
    JWT_ACCESS_MINUTES: int = 60
    JWT_REFRESH_DAYS: int = 30
    FIELD_ENCRYPTION_KEY: str

    CORS_ORIGINS: str = "http://localhost:3000"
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

    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_DIR: str = "/tmp/leakeybid_storage"

    WORKER_INTERVAL_SECONDS: int = 5
    SSE_HEARTBEAT_SECONDS: int = 15
    RATE_LIMIT_ENABLED: bool = True
    MAX_UPLOAD_BYTES: int = 10485760

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_dev(self) -> bool:
        return self.ENV.lower() in ("dev", "development", "test")


@lru_cache
def get_settings() -> Settings:
    return Settings()
