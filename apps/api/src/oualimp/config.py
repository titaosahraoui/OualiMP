from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from oualimp.origincheck import normalised_origin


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
    # Origins allowed to write besides the request's own host (issue #91): the pilot's web app, whose
    # rewrite forwards /api/* with the API's own Host (ADR 0007). Empty on the VPS. A JSON list in the
    # environment, e.g. OUALIMP_ALLOWED_ORIGINS='["https://oualimp.onrender.com"]'.
    allowed_origins: list[str] = []
    # Request bodies over this get 413 request_too_large (issue #93). Caddy also caps at 1 MB on the VPS.
    max_body_bytes: int = 1_048_576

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
    # libpq sslmode for both URLs built from parts: `require` on Neon (ADR 0007); unset on the VPS.
    db_sslmode: str | None = None

    # Alembic and `set-app-db-password` connect as the schema owner; the application itself
    # connects as a non-owner role (ADR 0003). When unset, the application URL is used (dev).
    migration_database_url: str | None = None
    migration_db_user: str = "oualimp"
    migration_db_password: str | None = None

    @field_validator("allowed_origins")
    @classmethod
    def origins_are_exact(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            if normalised_origin(origin) is None:
                raise ValueError(f"{origin!r} is not scheme://host[:port] (no path, no trailing slash)")
        return origins

    @model_validator(mode="after")
    def build_database_url_from_parts(self) -> "Settings":
        if self.db_host and self.db_password is not None:
            query = {"sslmode": self.db_sslmode} if self.db_sslmode else {}
            self.database_url = URL.create(
                "postgresql+psycopg",
                username=self.db_user,
                password=self.db_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
                query=query,
            ).render_as_string(hide_password=False)
            if self.migration_db_password is not None:
                self.migration_database_url = URL.create(
                    "postgresql+psycopg",
                    username=self.migration_db_user,
                    password=self.migration_db_password,
                    host=self.db_host,
                    port=self.db_port,
                    database=self.db_name,
                    query=query,
                ).render_as_string(hide_password=False)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
