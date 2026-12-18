import os
from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _to_async_pg(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://") :]
    return url


def _to_sync_pg(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg2://" + url[len("postgresql+asyncpg://") :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "AIG MediBridge API"
    APP_ENV: str = "development"
    DEMO_MODE: bool = True
    DEMO_PASSWORD: str = "DemoPass@2026"

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/aig_medibridge"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/aig_medibridge"
    TEST_DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/medibridge_test"

    REDIS_URL: str = "memory://"
    CELERY_BROKER_URL: str = "memory://"
    CELERY_RESULT_BACKEND: str = "cache+memory://"
    CELERY_ALWAYS_EAGER: bool = True

    JWT_SECRET: str = "aig-medibridge-super-secret-key-change-in-prod-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    LIS_API_KEY: str = "aig-lis-webhook-secret-key-2026"
    ERP_BASE_URL: str = "http://127.0.0.1:8000"
    MOCK_ERP_FAIL_RATE: float = 0.0
    LOG_LEVEL: str = "INFO"

    @model_validator(mode="after")
    def _normalize_cloud_urls(self) -> "Settings":
        default_sync = "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/aig_medibridge"
        self.DATABASE_URL = _to_async_pg(self.DATABASE_URL)
        if self.SYNC_DATABASE_URL == default_sync and "127.0.0.1" not in self.DATABASE_URL:
            self.SYNC_DATABASE_URL = _to_sync_pg(self.DATABASE_URL)
        else:
            self.SYNC_DATABASE_URL = _to_sync_pg(self.SYNC_DATABASE_URL)

        port = os.getenv("PORT")
        if port and self.ERP_BASE_URL == "http://127.0.0.1:8000":
            self.ERP_BASE_URL = f"http://127.0.0.1:{port}"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
