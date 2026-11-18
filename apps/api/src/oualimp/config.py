from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OUALIMP_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:55432/oualimp"
    test_database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:55432/oualimp_test"
    session_idle_minutes: int = 30
    cookie_secure: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
