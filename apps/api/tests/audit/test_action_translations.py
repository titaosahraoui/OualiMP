"""Every audited action has a French label in the web's catalogue, so the Journal never shows a raw code."""

import ast
import json
import re
from pathlib import Path

API_SRC = Path(__file__).resolve().parents[2] / "src" / "oualimp" / "modules"
FR_JSON = Path(__file__).resolve().parents[3] / "web" / "src" / "i18n" / "fr.json"
ACTION = re.compile(r"^[a-z_]+\.[a-z_]+$")
# The functions that write an audit event: the audit module's own, and the modules' thin wrappers.
RECORDERS = {"record_event", "audit", "_audit"}


def _audited_actions() -> dict[str, str]:
    """Each action literal handed to a recorder, with the file that records it."""
    found: dict[str, str] = {}
    for path in API_SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if name not in RECORDERS:
                continue
            candidates = [k.value for k in node.keywords if k.arg == "action"] + list(node.args)
            for c in candidates:
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and ACTION.match(c.value):
                    found.setdefault(c.value, str(path.relative_to(API_SRC)))
                    break
    return found


def test_the_collector_sees_the_audited_actions():
    # Guards the collector itself: if it found nothing, the check below would pass vacuously.
    actions = _audited_actions()
    assert {"order.cancelled", "vehicle.out_of_service", "customers.imported", "user.created"} <= set(actions)


def test_every_audit_action_has_a_french_label():
    labels = json.loads(FR_JSON.read_text(encoding="utf-8"))["audit"]["action"]
    missing = {a: f for a, f in _audited_actions().items() if a not in labels}
    assert not missing, "Audited actions without a French label in fr.json audit.action: " + ", ".join(
        f"{a} ({f})" for a, f in sorted(missing.items())
    )
