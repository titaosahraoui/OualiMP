from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from oualimp.db import get_db
from oualimp.main import create_app


def test_health_checks_the_database(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


class DownSession:
    """Stands in for a session whose database is unreachable."""

    def execute(self, *_args, **_kwargs):
        raise OperationalError("select 1", {}, ConnectionRefusedError("connection refused"))


def test_health_is_503_when_the_database_does_not_answer(caplog):
    app = create_app()
    app.dependency_overrides[get_db] = DownSession
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"detail": "database_unavailable"}
    assert any(rec.message == "database_unavailable" and rec.exc_info for rec in caplog.records)


def test_liveness_does_not_touch_the_database():
    app = create_app()

    def no_db() -> Iterator[Session]:
        raise AssertionError("liveness must not open a database session")
        yield  # pragma: no cover

    app.dependency_overrides[get_db] = no_db
    r = TestClient(app).get("/api/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
