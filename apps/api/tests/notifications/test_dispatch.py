"""Web Push to the Admins when an Override is requested or a Refund Decision waits (ADR 0005): queued on the
session, sent only after commit, never with an amount or a Customer name."""

import json
import logging
import uuid
from types import SimpleNamespace

from concrete.helpers import confirmed_order, make_order
from conftest import make_user
import pytest
from pywebpush import WebPushException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from oualimp.modules.cashdesk import request_override
from oualimp.modules.identity import CurrentUser, Plant, User
from oualimp.modules.notifications import PushSubscription, notify_admins, sender, service


def subscribe(db, user: User, endpoint: str) -> PushSubscription:
    sub = PushSubscription(user_id=user.id, endpoint=endpoint, p256dh="BSecretP256dh", auth="SecretAuth")
    db.add(sub)
    db.flush()
    return sub


def user(db, username: str) -> User:
    return db.scalar(select(User).where(User.username == username))


def actor(u: User) -> CurrentUser:
    return CurrentUser(
        id=u.id, username=u.username, full_name=u.full_name, role=u.role, plant_ids=frozenset(p.id for p in u.plants)
    )


def test_override_request_pushes_every_active_admin_once_after_commit(
    db, push_on, sent, admin_client, cashier_client, agent_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    subscribe(db, make_user(db, username="admin2"), "https://web.push.apple.com/admin-2")
    subscribe(db, make_user(db, username="gone", active=False), "https://web.push.apple.com/inactive")
    subscribe(db, user(db, "cashier"), "https://web.push.apple.com/cashier")
    o = make_order(agent_client, db, customer)
    assert sent == []

    r = cashier_client.post(f"/api/orders/{o['id']}/override-requests")
    assert r.status_code == 201, r.text

    assert sorted(sub.endpoint for sub, _ in sent) == [
        "https://web.push.apple.com/admin-1",
        "https://web.push.apple.com/admin-2",
    ]
    _, payload = sent[0]
    assert payload == {
        "title": "Dérogation demandée",
        "body": f"Commande {o['number']} · Centrale 1",
        "url": "/admin/approvals",
        "badge": 1,
        "tag": "approvals",
        "renotify": True,
    }


def test_nothing_is_pushed_before_commit(db, push_on, sent, admin_client, cashier_client, agent_client, customer):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = make_order(agent_client, db, customer)
    request_override(db, uuid.UUID(o["id"]), actor=actor(user(db, "cashier")))
    db.flush()
    assert sent == []
    db.commit()
    assert len(sent) == 1


def test_nothing_is_pushed_when_the_transaction_rolls_back(
    db, push_on, sent, admin_client, cashier_client, agent_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = make_order(agent_client, db, customer)
    db.commit()

    request_override(db, uuid.UUID(o["id"]), actor=actor(user(db, "cashier")))
    db.rollback()
    assert sent == []
    db.commit()  # a later commit on the same session must not send the rolled-back message
    assert sent == []


def test_a_savepoint_commit_does_not_send(db, push_on, sent, admin_client):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    notify_admins(db, kind="override_requested", reference="C-0001", plant_code="P9")
    with db.begin_nested():
        pass
    assert sent == []
    db.commit()
    assert [p["body"] for _, p in sent] == ["Commande C-0001 · P9"]  # an unknown Plant shows its code


def test_payload_has_no_amount_and_no_customer_name(
    db, push_on, sent, admin_client, cashier_client, agent_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = make_order(agent_client, db, customer)
    pay = cashier_client.post(f"/api/orders/{o['id']}/payments", json={"method": "cash", "amount": "10000.00"})
    assert pay.status_code == 201, pay.text
    assert cashier_client.post(f"/api/orders/{o['id']}/override-requests").status_code == 201

    ((_, payload),) = sent
    text = json.dumps(payload, ensure_ascii=False)
    assert customer.name not in text
    for amount in (o["total_ttc"], "13324.00", "13324", "10000", "23324"):
        assert amount not in text
    assert len(text.encode()) <= 4096


def test_refund_decision_pushes(
    db, push_on, sent, admin_client, cashier_client, agent_client, manager_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    assert sent == []

    r = manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Chantier annulé"})
    assert r.status_code == 200, r.text

    ((sub, payload),) = sent
    assert sub.endpoint == "https://web.push.apple.com/admin-1"
    assert payload["title"] == "Remboursement à décider"
    assert payload["body"] == f"Commande {o['number']} · Centrale 1"
    assert (payload["badge"], payload["url"], payload["tag"]) == (1, "/admin/approvals", "approvals")
    assert customer.name not in json.dumps(payload, ensure_ascii=False)


def test_the_badge_counts_pending_requests_and_decisions(
    db, push_on, sent, admin_client, cashier_client, agent_client, manager_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = confirmed_order(agent_client, cashier_client, db, customer)
    assert manager_client.post(f"/api/orders/{o['id']}/close", json={"reason": "Fin"}).status_code == 200
    o2 = make_order(agent_client, db, customer)
    assert cashier_client.post(f"/api/orders/{o2['id']}/override-requests").status_code == 201
    assert [p["badge"] for _, p in sent] == [1, 2]


def gone(status: int):
    def raise_(*args, **kwargs):
        raise WebPushException("push failed", response=SimpleNamespace(status_code=status, text="x"))

    return raise_


def test_410_deletes_the_subscription(
    db, push_on, inline_pool, monkeypatch, admin_client, cashier_client, agent_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    subscribe(db, make_user(db, username="admin2"), "https://web.push.apple.com/admin-2")
    monkeypatch.setattr(sender, "webpush", gone(410))
    o = make_order(agent_client, db, customer)

    assert cashier_client.post(f"/api/orders/{o['id']}/override-requests").status_code == 201

    assert db.scalars(select(PushSubscription.endpoint)).all() == []


def test_other_failures_keep_the_subscription_and_log_the_host_only(
    db, push_on, inline_pool, monkeypatch, caplog, admin_client, cashier_client, agent_client, customer
):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    monkeypatch.setattr(sender, "webpush", gone(500))
    o = make_order(agent_client, db, customer)

    with caplog.at_level(logging.WARNING, logger="oualimp.notifications"):
        assert cashier_client.post(f"/api/orders/{o['id']}/override-requests").status_code == 201

    assert db.scalars(select(PushSubscription.endpoint)).all() == ["https://web.push.apple.com/admin-1"]
    logged = " ".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert "web.push.apple.com" in logged
    for secret in ("admin-1", "BSecretP256dh", "SecretAuth", "private-key-for-tests"):
        assert secret not in logged


def test_dispatch_sends_high_urgency_with_a_one_hour_ttl(db, push_on, inline_pool, monkeypatch, admin_client):
    calls = []
    monkeypatch.setattr(sender, "webpush", lambda **kw: calls.append(kw))
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    notify_admins(db, kind="refund_decision_pending", reference="C-0007", plant_code="P9")
    db.commit()

    (kw,) = calls
    assert kw["subscription_info"] == {
        "endpoint": "https://web.push.apple.com/admin-1",
        "keys": {"p256dh": "BSecretP256dh", "auth": "SecretAuth"},
    }
    assert (kw["ttl"], kw["headers"]) == (3600, {"Urgency": "high"})
    assert kw["vapid_private_key"] == "private-key-for-tests"
    assert kw["vapid_claims"] == {"sub": "mailto:admin@localhost"}
    assert json.loads(kw["data"])["title"] == "Remboursement à décider"


def test_no_keys_configured_means_no_calls_and_no_error(
    db, sent, caplog, monkeypatch, admin_client, cashier_client, agent_client, customer
):
    monkeypatch.setattr(service, "_off_logged", False)  # as in a fresh process
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    o = make_order(agent_client, db, customer)
    with caplog.at_level(logging.INFO, logger="oualimp.notifications"):
        assert cashier_client.post(f"/api/orders/{o['id']}/override-requests").status_code == 201
        notify_admins(db, kind="override_requested", reference="C-0001", plant_code="P9")
        db.commit()
    assert sent == []
    assert [r.getMessage() for r in caplog.records if r.name == "oualimp.notifications"] == ["push_off"]


def test_a_business_flush_error_reaches_the_caller_unchanged(db, push_on, sent, caplog, admin_client):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    db.commit()
    notify_admins(db, kind="override_requested", reference="C-0001", plant_code="P9")
    db.add(Plant(code="DUP", name="A"))
    db.add(Plant(code="DUP", name="B"))  # unique code: fails at the commit's flush
    with caplog.at_level(logging.INFO, logger="oualimp.notifications"):
        with pytest.raises(IntegrityError):
            db.commit()
    db.rollback()
    assert sent == []
    assert "push_prepare_failed" not in [r.getMessage() for r in caplog.records]


def test_a_dispatch_that_raises_is_logged_and_does_not_propagate(db, push_on, monkeypatch, caplog, admin_client):
    def boom(sub, payload, session_factory):
        raise RuntimeError("secret detail https://web.push.apple.com/admin-1")

    monkeypatch.setattr(sender, "dispatch", boom)
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    notify_admins(db, kind="override_requested", reference="C-0001", plant_code="P9")
    with caplog.at_level(logging.WARNING, logger="oualimp.notifications"):
        db.commit()  # does not raise
    (record,) = [r for r in caplog.records if r.getMessage() == "push_dispatch_failed"]
    assert (record.host, record.error) == ("web.push.apple.com", "RuntimeError")
    assert "secret detail" not in str(vars(record))


def test_the_log_host_never_raises():
    assert sender.host("https://[x") == "?"
    assert sender.host("not a url") == "?"
    assert sender.host("https://fcm.googleapis.com/fcm/send/abc") == "fcm.googleapis.com"


def test_a_rolled_back_savepoint_drops_only_what_it_queued(db, push_on, sent, admin_client):
    subscribe(db, user(db, "admin"), "https://web.push.apple.com/admin-1")
    notify_admins(db, kind="override_requested", reference="C-0001", plant_code="P9")
    try:
        with db.begin_nested():
            notify_admins(db, kind="refund_decision_pending", reference="C-0002", plant_code="P9")
            raise RuntimeError("undo the savepoint")
    except RuntimeError:
        pass
    db.commit()
    assert [p["body"] for _, p in sent] == ["Commande C-0001 · P9"]
