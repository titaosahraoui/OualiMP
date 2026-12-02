from sqlalchemy import make_url

from oualimp.config import Settings


def test_database_url_survives_special_characters_in_password():
    s = Settings(db_host="db", db_user="oualimp", db_password="p@ss%41:/#word", db_name="oualimp")
    url = make_url(s.database_url)
    assert (url.host, url.username, url.password, url.database) == ("db", "oualimp", "p@ss%41:/#word", "oualimp")


def test_explicit_database_url_is_used_when_no_password_parts_given():
    s = Settings(database_url="postgresql+psycopg://u:p@h:1/d")
    assert s.database_url == "postgresql+psycopg://u:p@h:1/d"


PARTS = {"db_host": "ep-x.eu-central-1.aws.neon.tech", "db_user": "oualimp_app", "db_password": "app"}


def test_sslmode_reaches_both_connection_strings_when_set():
    """Neon needs TLS (ADR 0007); both the API's and the migration's URLs carry it."""
    s = Settings(**PARTS, migration_db_password="owner", db_sslmode="require")
    assert make_url(s.database_url).query == {"sslmode": "require"}
    assert make_url(s.migration_database_url).query == {"sslmode": "require"}
    assert make_url(s.migration_database_url).username == "oualimp"


def test_without_sslmode_the_connection_strings_are_unchanged():
    """The VPS (compose.prod.yml) sets no sslmode."""
    s = Settings(**PARTS, migration_db_password="owner")
    assert s.database_url == "postgresql+psycopg://oualimp_app:app@ep-x.eu-central-1.aws.neon.tech:5432/oualimp"
    assert s.migration_database_url == "postgresql+psycopg://oualimp:owner@ep-x.eu-central-1.aws.neon.tech:5432/oualimp"


def test_allowed_origins_are_read_from_a_json_list_in_the_environment(monkeypatch):
    monkeypatch.setenv("OUALIMP_ALLOWED_ORIGINS", '["https://oualimp.onrender.com"]')
    assert Settings().allowed_origins == ["https://oualimp.onrender.com"]
