import pytest
from sqlalchemy.exc import IntegrityError

from oualimp.modules.identity import Plant, Role, User, hash_password, verify_password


def test_roles_have_exact_values():
    assert [r.value for r in Role] == ["commercial_agent", "cashier", "gate_guard", "manager", "admin"]


def test_password_roundtrip_uses_argon2id():
    h = hash_password("s3cretpass")
    assert h.startswith("$argon2id$")
    assert verify_password("s3cretpass", h)
    assert not verify_password("wrong-pass", h)


def test_verify_password_is_false_for_garbage_hash():
    assert not verify_password("anything", "not-a-hash")


def test_plant_code_format_enforced(db):
    db.add(Plant(code="p-1", name="X"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_plant_code_unique(db):
    db.add_all([Plant(code="P1", name="A"), Plant(code="P1", name="B")])
    with pytest.raises(IntegrityError):
        db.flush()


def test_user_has_one_role_and_plants(db):
    p = Plant(code="P1", name="Centrale 1")
    u = User(username="ali", full_name="Ali", password_hash="x", role=Role.CASHIER, plants=[p])
    db.add(u)
    db.flush()
    db.expire_all()
    loaded = db.get(User, u.id)
    assert loaded.role is Role.CASHIER
    assert [pl.code for pl in loaded.plants] == ["P1"]
    assert loaded.active is True and loaded.failed_logins == 0 and loaded.locked_until is None


def test_username_unique(db):
    db.add_all(
        [
            User(username="ali", full_name="A", password_hash="x", role=Role.ADMIN),
            User(username="ali", full_name="B", password_hash="x", role=Role.ADMIN),
        ]
    )
    with pytest.raises(IntegrityError):
        db.flush()
