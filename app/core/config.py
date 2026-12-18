from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    return Settings()
