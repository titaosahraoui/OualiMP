"""Push test fixtures: VAPID keys on, the thread pool replaced by an inline executor, `sender.dispatch` recorded."""

import pytest

from oualimp.config import get_settings
from oualimp.modules.notifications import sender, service


class InlineExecutor:
    """Runs each submitted call at once, so assertions right after a commit are not racy."""

    def submit(self, fn, *args, **kwargs):
        fn(*args, **kwargs)


@pytest.fixture
def inline_pool(monkeypatch):
    monkeypatch.setattr(service, "_executor", InlineExecutor())


@pytest.fixture
def push_on(monkeypatch, inline_pool):
    settings = get_settings()
    monkeypatch.setattr(settings, "vapid_public_key", "BPublicKeyForTests")
    monkeypatch.setattr(settings, "vapid_private_key", "private-key-for-tests")


@pytest.fixture
def sent(monkeypatch, inline_pool) -> list[tuple]:
    """Every (subscription, payload) handed to `sender.dispatch`."""
    calls: list[tuple] = []
    monkeypatch.setattr(sender, "dispatch", lambda sub, payload, session_factory: calls.append((sub, payload)))
    return calls
