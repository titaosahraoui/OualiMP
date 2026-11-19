import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException

from oualimp.modules.identity import CurrentUser, Role, ensure_plant_access
from oualimp.money import round_cents

P1, P2 = uuid.uuid4(), uuid.uuid4()


def user(role: Role, plants: set[uuid.UUID]) -> CurrentUser:
    return CurrentUser(id=uuid.uuid4(), username="u", full_name="U", role=role, plant_ids=frozenset(plants))


def test_plant_access():
    ensure_plant_access(user(Role.ADMIN, set()), P1)
    agent = user(Role.COMMERCIAL_AGENT, {P1})
    ensure_plant_access(agent, P1)
    with pytest.raises(HTTPException) as e:
        ensure_plant_access(agent, P2)
    assert (e.value.status_code, e.value.detail) == (403, "plant_forbidden")


def test_round_cents_half_up():
    assert round_cents(Decimal("0.005")) == Decimal("0.01")
    assert round_cents(Decimal("2.675")) == Decimal("2.68")
    assert str(round_cents(Decimal("-0.001"))) == "0.00"
