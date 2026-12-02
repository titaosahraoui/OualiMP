from contextlib import nullcontext

import pytest
from conftest import DEFAULT_PASSWORD, login, make_user
from sqlalchemy import select

from oualimp.cli import main
from oualimp.modules.identity import Role, User


def run(db, *args: str) -> int:
    return main(list(args), session_factory=lambda: nullcontext(db))


def test_create_admin_then_log_in(db, client, capsys):
    code = run(db, "create-admin", "--username", " Admin ", "--full-name", "Chef Admin", "--password", DEFAULT_PASSWORD)
    assert code == 0
    assert "admin" in capsys.readouterr().out
    user = db.scalar(select(User).where(User.username == "admin"))
    assert user.role is Role.ADMIN and user.full_name == "Chef Admin"
    assert login(client, "admin").status_code == 200


def test_create_admin_refuses_existing_username(db, capsys):
    run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", DEFAULT_PASSWORD)
    code = run(db, "create-admin", "--username", "ADMIN", "--full-name", "B", "--password", DEFAULT_PASSWORD)
    assert code == 1
    assert "already exists" in capsys.readouterr().err
    assert db.scalar(select(User).where(User.username == "admin")).full_name == "A"


def test_create_admin_refuses_short_password(db, capsys):
    code = run(db, "create-admin", "--username", "admin", "--full-name", "A", "--password", "short")
    assert code == 1
    assert "at least 10" in capsys.readouterr().err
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
    answers = iter([DEFAULT_PASSWORD, DEFAULT_PASSWORD])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert run(db, "create-admin", "--username", "admin", "--full-name", "A") == 0


def test_create_admin_prompt_mismatch_fails(db, monkeypatch, capsys):
    answers = iter([DEFAULT_PASSWORD, "password124"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert run(db, "create-admin", "--username", "admin", "--full-name", "A") == 1
    assert "do not match" in capsys.readouterr().err


# --- import-customers -------------------------------------------------------------------------

IMPORT_CSV = (
    "N°Client;Nom/Prénom;Entreprise;Téléphone;Solde;Dette;Dette max\n"
    "C001;;Sarl Atlas;0550 12 34 56;12 500,00;0;50 000\n"
    "C002;Amine B.;;;0;2500;0\n"
    "C003;Nadia K.;;;300;300;\n"
)


def _csv(tmp_path, text: str = IMPORT_CSV) -> str:
    path = tmp_path / "clients.csv"
    path.write_bytes(text.encode("cp1252"))
    return str(path)


def _importer(db, role: Role = Role.ADMIN, active: bool = True) -> None:
    make_user(db, username="importer", role=role, active=active)


def _customers(db):
    from oualimp.modules.customers import Customer

    return db.scalars(select(Customer)).all()


def test_import_dry_run_writes_nothing(db, tmp_path, capsys):
    _importer(db)
    assert run(db, "import-customers", _csv(tmp_path), "--by", "importer") == 0
    out = capsys.readouterr().out
    assert "3 to create" in out and "opening total 10000.00" in out and "dry run: nothing written" in out
    assert _customers(db) == []


def test_import_commit(db, tmp_path, capsys):
    _importer(db)
    assert run(db, "import-customers", _csv(tmp_path), "--by", "importer", "--commit") == 0
    assert "3 created" in capsys.readouterr().out
    assert sorted(c.legacy_number for c in _customers(db)) == ["C001", "C002", "C003"]


def test_import_rerun_reports_skipped(db, tmp_path, capsys):
    _importer(db)
    run(db, "import-customers", _csv(tmp_path), "--by", "importer", "--commit")
    capsys.readouterr()
    assert run(db, "import-customers", _csv(tmp_path), "--by", "importer", "--commit") == 0
    out = capsys.readouterr().out
    assert "0 created" in out and "skipped (already imported): C001, C002, C003" in out


def test_import_rolls_back_on_any_error(db, tmp_path, capsys):
    _importer(db)
    bad = IMPORT_CSV.replace("Amine B.;;;", "Amine B.;;12;")
    assert run(db, "import-customers", _csv(tmp_path, bad), "--by", "importer", "--commit") == 1
    assert "line 3: phone_invalid" in capsys.readouterr().err
    assert _customers(db) == []


def test_import_parse_errors_exit_1(db, tmp_path, capsys):
    _importer(db)
    assert run(db, "import-customers", _csv(tmp_path, "nom;solde\nAli;0\n"), "--by", "importer") == 1
    assert "line 1: column_missing numero" in capsys.readouterr().err


@pytest.mark.parametrize("role, active", [(Role.COMMERCIAL_AGENT, True), (Role.ADMIN, False)])
def test_import_requires_active_admin(db, tmp_path, capsys, role, active):
    _importer(db, role, active)
    assert run(db, "import-customers", _csv(tmp_path), "--by", "importer", "--commit") == 1
    assert "error: --by must name an active Admin" in capsys.readouterr().err
    assert _customers(db) == []


def test_import_unreadable_file(db, tmp_path, capsys):
    _importer(db)
    assert run(db, "import-customers", str(tmp_path / "missing.csv"), "--by", "importer") == 2
    assert "error: cannot read" in capsys.readouterr().err


def test_import_undefined_cp1252_byte_is_reported_not_a_traceback(db, tmp_path, capsys):
    _importer(db)
    path = tmp_path / "clients.csv"
    path.write_bytes(IMPORT_CSV.encode("cp1252").replace(b"Amine", b"Am\x81ne"))
    assert run(db, "import-customers", str(path), "--by", "importer") == 1
    assert "line 0: encoding_invalid" in capsys.readouterr().err
    assert _customers(db) == []


def test_import_dry_run_writes_no_audit_event(db, tmp_path, capsys, monkeypatch):
    """No audit write, so the dry run never holds the audit-chain lock that blocks the application."""
    import oualimp.modules.customers.importing as importing

    def no_audit(*args, **kwargs):
        raise AssertionError("a dry run must not write audit events")

    monkeypatch.setattr(importing, "record_event", no_audit)
    _importer(db)
    assert run(db, "import-customers", _csv(tmp_path), "--by", "importer") == 0
    assert "3 to create" in capsys.readouterr().out


def test_gen_vapid_keys_prints_two_base64url_keys_that_match(db, capsys):
    import base64
    import re

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from py_vapid import Vapid02

    assert run(db, "gen-vapid-keys") == 0
    out = capsys.readouterr().out
    public = re.search(r"^OUALIMP_VAPID_PUBLIC_KEY=([A-Za-z0-9_-]+)$", out, re.M).group(1)
    private = re.search(r"^OUALIMP_VAPID_PRIVATE_KEY=([A-Za-z0-9_-]+)$", out, re.M).group(1)

    def unb64(s: str) -> bytes:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

    assert len(unb64(public)) == 65 and unb64(public)[0] == 4  # uncompressed P-256 point
    # the form webpush(vapid_private_key=...) takes: it loads and gives back the printed public key
    loaded = Vapid02.from_string(private)
    point = loaded.private_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    assert point == unb64(public)
    assert isinstance(loaded.private_key, ec.EllipticCurvePrivateKey)


def test_gen_vapid_keys_makes_a_new_pair_each_time(db, capsys):
    run(db, "gen-vapid-keys")
    first = capsys.readouterr().out
    run(db, "gen-vapid-keys")
    assert capsys.readouterr().out != first
