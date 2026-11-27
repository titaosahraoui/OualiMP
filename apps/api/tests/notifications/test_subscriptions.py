"""Push subscriptions: each device's Web Push endpoint, tied to the user logged in on it (ADR 0005)."""

import pytest
from conftest import client_as, make_test_client
from sqlalchemy import select

from oualimp.modules.identity import Role, User
from oualimp.modules.notifications import PushSubscription

ENDPOINT = "https://web.push.apple.com/QGuMv3cY-device-1"


def body(endpoint: str = ENDPOINT, p256dh: str = "BKeyOne", auth: str = "authOne") -> dict:
    return {"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}


def subscriptions(db) -> list[tuple[str, str, str, str]]:
    rows = db.execute(
        select(User.username, PushSubscription.endpoint, PushSubscription.p256dh, PushSubscription.auth)
        .join(User, User.id == PushSubscription.user_id)
        .order_by(User.username, PushSubscription.endpoint)
    )
    return [tuple(r) for r in rows]


def test_put_is_idempotent_and_ties_to_the_caller(db):
    admin = client_as(db, Role.ADMIN)
    cashier = client_as(db, Role.CASHIER)

    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert admin.put("/api/notifications/subscription", json=body(p256dh="BKeyTwo", auth="authTwo")).status_code == 204
    assert subscriptions(db) == [("admin", ENDPOINT, "BKeyTwo", "authTwo")]

    # The same device, now logged in as someone else: the endpoint follows the current user.
    assert cashier.put("/api/notifications/subscription", json=body()).status_code == 204
    assert subscriptions(db) == [("cashier", ENDPOINT, "BKeyOne", "authOne")]


def test_put_records_the_user_agent(db):
    admin = client_as(db, Role.ADMIN)
    r = admin.put("/api/notifications/subscription", json=body(), headers={"User-Agent": "iPhone Safari"})
    assert r.status_code == 204
    assert db.scalar(select(PushSubscription.user_agent)) == "iPhone Safari"


def test_put_refuses_an_endpoint_that_is_not_https(db):
    admin = client_as(db, Role.ADMIN)
    r = admin.put("/api/notifications/subscription", json=body("http://10.0.0.1/internal"))
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_request"})
    assert subscriptions(db) == []


def test_delete_only_removes_the_callers_own(db):
    admin = client_as(db, Role.ADMIN)
    cashier = client_as(db, Role.CASHIER)
    other = "https://web.push.apple.com/device-2"
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert cashier.put("/api/notifications/subscription", json=body(other)).status_code == 204

    assert cashier.request("DELETE", "/api/notifications/subscription", json={"endpoint": ENDPOINT}).status_code == 204
    assert [s[:2] for s in subscriptions(db)] == [("admin", ENDPOINT), ("cashier", other)]

    assert admin.request("DELETE", "/api/notifications/subscription", json={"endpoint": ENDPOINT}).status_code == 204
    assert [s[:2] for s in subscriptions(db)] == [("cashier", other)]


def test_requires_login(db):
    with make_test_client(db) as c:
        for method, path, payload in [
            ("GET", "/api/notifications/vapid-public-key", None),
            ("PUT", "/api/notifications/subscription", body()),
            ("DELETE", "/api/notifications/subscription", {"endpoint": ENDPOINT}),
        ]:
            r = c.request(method, path, json=payload)
            assert (r.status_code, r.json()) == (401, {"detail": "not_authenticated"}), (method, path)
    assert subscriptions(db) == []


def test_public_key_is_null_when_unconfigured(db):
    admin = client_as(db, Role.ADMIN)
    assert admin.get("/api/notifications/vapid-public-key").json() == {"key": None}


def test_public_key_is_served_when_configured(db, push_on):
    admin = client_as(db, Role.ADMIN)
    assert admin.get("/api/notifications/vapid-public-key").json() == {"key": "BPublicKeyForTests"}


def test_logout_deletes_the_subscription_named_in_the_body(db):
    admin = client_as(db, Role.ADMIN)
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert admin.post("/api/auth/logout", json={"endpoint": ENDPOINT}).status_code == 204
    assert subscriptions(db) == []


def test_logout_deletes_the_subscription_named_in_the_header(db):
    admin = client_as(db, Role.ADMIN)
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert admin.post("/api/auth/logout", headers={"X-Push-Endpoint": ENDPOINT}).status_code == 204
    assert subscriptions(db) == []


def test_logout_keeps_another_users_subscription(db):
    admin = client_as(db, Role.ADMIN)
    cashier = client_as(db, Role.CASHIER)
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert cashier.post("/api/auth/logout", json={"endpoint": ENDPOINT}).status_code == 204
    assert [s[:2] for s in subscriptions(db)] == [("admin", ENDPOINT)]


def test_logout_without_a_body_still_succeeds(db):
    admin = client_as(db, Role.ADMIN)
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    assert admin.post("/api/auth/logout").status_code == 204
    assert admin.get("/api/auth/me").status_code == 401
    assert [s[:2] for s in subscriptions(db)] == [("admin", ENDPOINT)]


@pytest.mark.parametrize(
    "content,content_type",
    [
        (b"{not json", "application/json"),
        (b'{"endpoint": 123}', "application/json"),
        (b'["https://web.push.apple.com/x"]', "application/json"),
        (b'{"endpoint": "' + ENDPOINT.encode() + b'"}', "text/plain;charset=UTF-8"),  # a sendBeacon
        (b"", None),
    ],
    ids=["invalid-json", "wrong-type", "not-an-object", "text-plain", "no-body"],
)
def test_logout_always_succeeds_whatever_the_body(db, content, content_type):
    admin = client_as(db, Role.ADMIN)
    assert admin.put("/api/notifications/subscription", json=body()).status_code == 204
    headers = {"Content-Type": content_type} if content_type else {}
    r = admin.post("/api/auth/logout", content=content, headers=headers)
    assert r.status_code == 204, r.text
    assert admin.get("/api/auth/me").status_code == 401
    expected = [] if content_type and content_type.startswith("text/plain") else [("admin", ENDPOINT)]
    assert [s[:2] for s in subscriptions(db)] == expected
