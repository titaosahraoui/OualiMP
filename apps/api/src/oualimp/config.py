from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OUALIMP_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:55432/oualimp"
    test_database_url: str = "postgresql+psycopg://oualimp:oualimp@localhost:55432/oualimp_test"
    session_idle_minutes: int = 30
    cookie_secure: bool = False
    company_name: str = "OualiMP"  # printed on Receipts
    log_level: str = "INFO"
    # /docs, /redoc and /openapi.json (issue #93): on in dev, off in production (compose.prod.yml).
    # `export_openapi` / `pnpm gen:contracts` build the schema in-process and work either way.
    api_docs: bool = True

    # Requests per minute (issue #89): login per client IP; reads and writes per session.
    rate_limit_login_per_minute: int = 10
    rate_limit_reads_per_minute: int = 600
    rate_limit_writes_per_minute: int = 120

    # Web Push to the Admins (ADR 0005). Push is off (nothing sent, one log line) while the keys are unset.
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str = "mailto:admin@localhost"

    # Production passes the connection as parts so any password character is safe
    # (pasting a password into a URL breaks on '@', '%', '/', ...).
    db_host: str | None = None
    db_port: int = 5432
    db_user: str = "oualimp"
    db_password: str | None = None
    db_name: str = "oualimp"

    # Alembic and `set-app-db-password` connect as the schema owner; the application itself
    # connects as a non-owner role (ADR 0003). When unset, the application URL is used (dev).
    migration_database_url: str | None = None
    migration_db_user: str = "oualimp"
    migration_db_password: str | None = None

    @model_validator(mode="after")
    def build_database_url_from_parts(self) -> "Settings":
        if self.db_host and self.db_password is not None:
            self.database_url = URL.create(
                "postgresql+psycopg",
                username=self.db_user,
                password=self.db_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
            if self.migration_db_password is not None:
                self.migration_database_url = URL.create(
                    "postgresql+psycopg",
                    username=self.migration_db_user,
                    password=self.migration_db_password,
                    host=self.db_host,
                    port=self.db_port,
                    database=self.db_name,
                ).render_as_string(hide_password=False)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
