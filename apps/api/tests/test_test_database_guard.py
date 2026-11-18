import pytest

from conftest import ensure_test_database


def test_refuses_a_database_not_named_test():
    with pytest.raises(RuntimeError, match="refusing to reset"):
        ensure_test_database("postgresql+psycopg://u:p@h:5432/oualimp")


def test_accepts_a_test_database():
    ensure_test_database("postgresql+psycopg://u:p@h:5432/oualimp_test")
