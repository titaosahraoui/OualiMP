from contextlib import nullcontext

from conftest import login
from sqlalchemy import select

from oualimp.cli import main
from oualimp.modules.identity import Role, User


def run(db, *args: str) -> int:
    return main(list(args), session_factory=lambda: nullcontext(db))


def test_create_admin_then_log_in(db, client, capsys):
    code = run(db, "create-admin", "--username", " Admin ", "--full-name", "Chef Admin", "--password", "password123")
    assert code == 0
    assert "admin" in capsys.readouterr().out
    user = db.scalar(select(User).where(User.username == "admin"))
    assert user.role is Role.ADMIN and user.full_name == "Chef Admin"
    assert login(client, "admin").status_code == 200


def test_create_admin_refuses_existing_username(db, capsys):
    run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", "password123")
    code = run(db, "create-admin", "--username", "ADMIN", "--full-name", "B", "--password", "password123")
    assert code == 1
    assert "already exists" in capsys.readouterr().err
    assert db.scalar(select(User).where(User.username == "admin")).full_name == "A"


def test_create_admin_refuses_short_password(db, capsys):
    code = run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", "short")
    assert code == 1
    assert "at least 8" in capsys.readouterr().err
    assert db.scalar(select(User)) is None


def test_create_admin_refuses_password_longer_than_login_accepts(db, capsys):
    code = run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", "x" * 257)
    assert code == 1
    assert "at most 256" in capsys.readouterr().err
    assert db.scalar(select(User)) is None


def test_create_admin_accepts_the_longest_password_login_accepts(db, client):
    assert run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", "x" * 256) == 0
    assert client.post("/api/auth/login", json={"username": "admin", "password": "x" * 256}).status_code == 200


def test_create_admin_prompts_for_password_when_not_given(db, monkeypatch):
    answers = iter(["password123", "password123"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert run(db, "create-admin", "--username", "admin", "--full-name", "A") == 0


def test_create_admin_prompt_mismatch_fails(db, monkeypatch, capsys):
    answers = iter(["password123", "password124"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert run(db, "create-admin", "--username", "admin", "--full-name", "A") == 1
    assert "do not match" in capsys.readouterr().err
