"""Notifications to the Admins (ADR 0005). Other modules call `notify_admins`, which only queues a message on
the session; the session hooks set up by `install` send it once the transaction commits, and drop it if the
transaction (or the savepoint it was queued in) rolls back.

The subscriptions, the inbox count and the Plant name are read in `before_commit`, on the committing session
and inside a savepoint: the reads see the transaction's own rows, take no second connection, and a failure
there drops the push without touching the business transaction. `after_commit` then only hands plain data
to the thread pool."""

import logging
import threading
import uuid
import weakref
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from sqlalchemy import delete, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, SessionTransaction, sessionmaker

from oualimp.config import get_settings
from oualimp.modules.identity import Plant, Role, User
from oualimp.modules.notifications import sender
from oualimp.modules.notifications.models import PushSubscription
from oualimp.modules.notifications.sender import Target

logger = logging.getLogger("oualimp.notifications")

Kind = Literal["override_requested", "refund_decision_pending"]
TITLES: dict[Kind, str] = {
    "override_requested": "Dérogation demandée",
    "refund_decision_pending": "Remboursement à décider",
}
APPROVALS_URL = "/admin/approvals"
TAG = "approvals"  # one Notification per device: a newer one replaces the previous one

QUEUE = "oualimp.push"  # db.info key: [(savepoint it was queued in or None, message)]
READY = "oualimp.push.ready"  # db.info key: (targets, payload), read in before_commit, sent in after_commit

# --- the inbox count, provided by the module that owns the inbox (cashdesk) ------------------------------

_inbox_counter: Callable[[Session], int] | None = None


def register_inbox_counter(fn: Callable[[Session], int]) -> None:
    """The À valider count (pending Override requests + pending Refund Decisions), sent as the badge."""
    global _inbox_counter
    _inbox_counter = fn


# --- subscriptions ----------------------------------------------------------------------------------------


def subscribe(
    db: Session, user_id: uuid.UUID, *, endpoint: str, p256dh: str, auth: str, user_agent: str | None
) -> None:
    """Upsert on the endpoint, tied to `user_id`: a device belongs to whoever logged in on it last.
    Delete then insert: the app role has no UPDATE on this table (ADR 0003)."""
    db.execute(delete(PushSubscription).where(PushSubscription.endpoint == endpoint))
    try:
        with db.begin_nested():
            db.add(
                PushSubscription(
                    user_id=user_id,
                    endpoint=endpoint,
                    p256dh=p256dh,
                    auth=auth,
                    user_agent=user_agent[:512] if user_agent else None,
                )
            )
    except IntegrityError:  # the same device subscribing twice at once: the other request's row stands
        pass


def forget_subscription(db: Session, user_id: uuid.UUID, endpoint: str) -> None:
    """Delete `user_id`'s subscription for this endpoint; someone else's is left alone."""
    db.execute(
        delete(PushSubscription).where(PushSubscription.endpoint == endpoint, PushSubscription.user_id == user_id)
    )


# --- queueing ---------------------------------------------------------------------------------------------


def notify_admins(db: Session, *, kind: Kind, reference: str, plant_code: str) -> None:
    """Queue a Notification to every active Admin; it is sent only once the transaction commits.

    `reference` is the Order number. Never pass an amount or a Customer name: the payload crosses Apple's
    and Google's servers and shows on a lock screen."""
    db.info.setdefault(QUEUE, []).append(
        (db.get_nested_transaction(), {"kind": kind, "reference": reference, "plant_code": plant_code})
    )


def vapid_public_key() -> str | None:
    """The key browsers subscribe with; None while push is off."""
    return get_settings().vapid_public_key if push_enabled() else None


def push_enabled() -> bool:
    # The process settings, as for the database connection (db.get_engine): the commit hooks run outside
    # any request, so this module never reads app.state.settings.
    s = get_settings()
    return bool(s.vapid_public_key and s.vapid_private_key)


# --- the session hooks ------------------------------------------------------------------------------------

_installed: "weakref.WeakSet[sessionmaker[Session]]" = weakref.WeakSet()
_off_logged = False
_executor: Any = None  # created on first use; tests swap in an inline executor
_executor_lock = threading.Lock()


def _pool() -> Any:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push")
        return _executor


def _log_off_once() -> None:
    global _off_logged
    if not _off_logged:
        _off_logged = True
        logger.info("push_off", extra={"reason": "OUALIMP_VAPID_PUBLIC_KEY or OUALIMP_VAPID_PRIVATE_KEY not set"})


def _prepare(db: Session, message: dict[str, str]) -> tuple[list[Target], dict[str, Any]]:
    plant = db.scalar(select(Plant.name).where(Plant.code == message["plant_code"]))
    badge = _inbox_counter(db) if _inbox_counter else 0
    rows = db.execute(
        select(PushSubscription.id, PushSubscription.endpoint, PushSubscription.p256dh, PushSubscription.auth)
        .join(User, User.id == PushSubscription.user_id)
        .where(User.role == Role.ADMIN, User.active.is_(True))
    )
    targets = [Target(id=r.id, endpoint=r.endpoint, p256dh=r.p256dh, auth=r.auth) for r in rows]
    payload = {
        "title": TITLES[message["kind"]],
        "body": f"Commande {message['reference']} · {plant or message['plant_code']}",
        "url": APPROVALS_URL,
        "badge": badge,
        "tag": TAG,
        "renotify": True,
    }
    return targets, payload


def _dispatch_logged(target: Target, payload: dict[str, Any], session_factory: sessionmaker[Session]) -> None:
    """Runs on a pool thread, where nobody reads the future: an error is logged here or never seen."""
    try:
        sender.dispatch(target, payload, session_factory)
    except Exception as e:
        logger.warning("push_dispatch_failed", extra={"host": sender.host(target.endpoint), "error": type(e).__name__})


def _within(tx: SessionTransaction | None, ended: SessionTransaction) -> bool:
    """Whether a message queued in savepoint `tx` (None: outside any) is undone when `ended` rolls back."""
    while tx is not None:
        if tx is ended:
            return True
        tx = tx.parent
    return False


def install(session_factory: sessionmaker[Session]) -> None:
    """Send the queued Notifications after the commits of sessions made by `session_factory` (idempotent).
    The same factory opens the sender's own sessions (a 404/410 deletes the subscription)."""
    if session_factory in _installed:
        return
    _installed.add(session_factory)

    def before_commit(db: Session) -> None:
        if db.in_nested_transaction():  # a savepoint released: the transaction goes on
            return
        queued = db.info.pop(QUEUE, None)
        if not queued:
            return
        if not push_enabled():
            _log_off_once()
            return
        # The business changes flush here, outside the guard: their errors reach the caller unchanged.
        db.flush()
        try:
            with db.begin_nested():
                # Several in one transaction share the tag, so only the last would show anyway.
                db.info[READY] = _prepare(db, queued[-1][1])
        except Exception as e:  # the type only: a SQL error's text carries its parameters
            logger.warning("push_prepare_failed", extra={"error": type(e).__name__})

    def after_commit(db: Session) -> None:
        if db.in_nested_transaction():
            return
        ready = db.info.pop(READY, None)
        if not ready:
            return
        targets, payload = ready
        try:
            pool = _pool()
            for target in targets:
                pool.submit(_dispatch_logged, target, payload, session_factory)
        except RuntimeError:  # the pool is shut down (interpreter exit): lost, like any failed push
            logger.warning("push_not_sent", extra={"reason": "pool_shut_down"})

    def after_soft_rollback(db: Session, previous: SessionTransaction) -> None:
        # Drop what the rolled-back savepoint queued; the rest still waits for the commit.
        queued = db.info.get(QUEUE)
        if queued:
            db.info[QUEUE] = [(tx, m) for tx, m in queued if not _within(tx, previous)]

    def after_transaction_end(db: Session, transaction: SessionTransaction) -> None:
        if transaction.parent is None:  # the whole transaction is over, committed or rolled back
            db.info.pop(QUEUE, None)
            db.info.pop(READY, None)

    event.listen(session_factory, "before_commit", before_commit)
    event.listen(session_factory, "after_commit", after_commit)
    event.listen(session_factory, "after_soft_rollback", after_soft_rollback)
    event.listen(session_factory, "after_transaction_end", after_transaction_end)
