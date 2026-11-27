"""Notifications: Web Push to the Admins when an approval waits (ADR 0005). Public interface of the module."""

from oualimp.modules.notifications.api import router
from oualimp.modules.notifications.models import PushSubscription
from oualimp.modules.notifications.service import (
    forget_subscription,
    install,
    notify_admins,
    register_inbox_counter,
)

__all__ = [
    "PushSubscription",
    "forget_subscription",
    "install",
    "notify_admins",
    "register_inbox_counter",
    "router",
]

from oualimp.modules.identity import register_logout_hook

register_logout_hook(forget_subscription)  # logout forgets the device's subscription, if it names it
