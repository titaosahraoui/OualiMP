from sqlalchemy import make_url

from oualimp.config import Settings


def test_database_url_survives_special_characters_in_password():
    s = Settings(db_host="db", db_user="oualimp", db_password="p@ss%41:/#word", db_name="oualimp")
    url = make_url(s.database_url)
    assert (url.host, url.username, url.password, url.database) == ("db", "oualimp", "p@ss%41:/#word", "oualimp")


def test_explicit_database_url_is_used_when_no_password_parts_given():
    s = Settings(database_url="postgresql+psycopg://u:p@h:1/d")
    assert s.database_url == "postgresql+psycopg://u:p@h:1/d"
