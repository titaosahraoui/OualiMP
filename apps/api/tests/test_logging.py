import io
import json
import logging

import pytest
from conftest import DEFAULT_PASSWORD, login, make_user
from fastapi.testclient import TestClient

from oualimp.logs import JsonFormatter, configure_logging
from oualimp.main import create_app


@pytest.fixture
def json_logs():
    """Everything logged during the test, as parsed JSON lines (formatted while the request runs)."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    finally:
        root.removeHandler(handler)


def requests_logged(lines: list[dict]) -> list[dict]:
    return [line for line in lines if line["message"] == "request"]


def test_a_request_id_is_generated_echoed_and_logged(json_logs):
    app = create_app()

    @app.get("/api/ping")
    def ping() -> dict[str, str]:
        logging.getLogger("oualimp.test").info("inside")
        return {"ok": "yes"}

    r = TestClient(app).get("/api/ping")
    request_id = r.headers["X-Request-ID"]
    assert len(request_id) == 32
    lines = json_logs()
    inside = next(line for line in lines if line["message"] == "inside")
    assert inside["request_id"] == request_id  # also set inside sync endpoints (thread pool)
    [req] = requests_logged(lines)
    assert req | {"duration_ms": 0} == {
        "time": req["time"],
        "level": "INFO",
        "logger": "oualimp.http",
        "message": "request",
        "request_id": request_id,
        "method": "GET",
        "path": "/api/ping",
        "status": 200,
        "duration_ms": 0,
    }


def app_with_ping():
    app = create_app()

    @app.get("/api/ping")
    def ping() -> dict[str, str]:
        return {"ok": "yes"}

    return app


def test_a_valid_incoming_request_id_is_kept():
    r = TestClient(app_with_ping()).get("/api/ping", headers={"X-Request-ID": "caddy-abc.123"})
    assert r.headers["X-Request-ID"] == "caddy-abc.123"


@pytest.mark.parametrize("bad", ["has space", "x" * 129, "quote\"", "new\\nline"])
def test_an_unsafe_incoming_request_id_is_replaced(bad):
    r = TestClient(app_with_ping()).get("/api/ping", headers={"X-Request-ID": bad})
    assert r.headers["X-Request-ID"] != bad
    assert len(r.headers["X-Request-ID"]) == 32


def test_an_unhandled_error_is_logged_with_its_traceback(json_logs):
    app = create_app()

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("kaput")

    r = TestClient(app).get("/api/boom")
    assert r.status_code == 500
    assert r.json() == {"detail": "internal_error"}
    request_id = r.headers["X-Request-ID"]
    lines = json_logs()
    [error] = [line for line in lines if line["message"] == "unhandled_error"]
    assert error["level"] == "ERROR"
    assert error["request_id"] == request_id
    assert error["path"] == "/api/boom"
    assert "Traceback" in error["exception"] and "RuntimeError: kaput" in error["exception"]
    [req] = requests_logged(lines)
    assert req["status"] == 500 and req["level"] == "WARNING"


def test_successful_health_checks_are_not_logged(json_logs):
    TestClient(create_app()).get("/api/health/live")
    assert requests_logged(json_logs()) == []


def test_passwords_and_session_cookies_never_reach_the_logs(db, client, json_logs):
    make_user(db, username="alice")
    r = login(client, "alice")
    assert r.status_code == 200
    cookie = next(iter(client.cookies.values()))
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/login", json={"username": "alice", "password": "wrong-one"})
    # The test client's own httpx logger is not the server's: leave it out.
    server_side = [line for line in json_logs() if not line["logger"].startswith("httpx")]
    text = "\n".join(json.dumps(line) for line in server_side)
    assert requests_logged(json_logs())  # the requests were logged...
    for secret in (DEFAULT_PASSWORD, "wrong-one", cookie):
        assert secret not in text  # ...without their secrets


def test_configure_logging_twice_installs_one_handler():
    configure_logging()
    configure_logging()
    root = logging.getLogger()
    assert sum(type(h).__name__ == "_OurHandler" for h in root.handlers) == 1
    assert logging.getLogger("uvicorn.error").propagate is True
    assert not logging.getLogger("uvicorn.access").hasHandlers()  # requests are logged by our middleware
