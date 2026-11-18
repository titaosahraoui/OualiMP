"""Audit: append-only, hash-chained trail of sensitive actions. Public interface of the module.

This is a bottom-level module: it depends on no other business module."""

from oualimp.modules.audit.api import router as audit_router
from oualimp.modules.audit.models import AuditEvent
from oualimp.modules.audit.service import changes, count_events, head, record_event, verify_chain

__all__ = ["AuditEvent", "audit_router", "changes", "count_events", "head", "record_event", "verify_chain"]
