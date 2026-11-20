from decimal import Decimal

import pytest
from conftest import client_as, make_user
from sqlalchemy import func, select, text

from oualimp.modules.accounts import AccountEntry, EntryKind, balance
from oualimp.modules.audit import AuditEvent
from oualimp.modules.audit.service import _CHAIN_LOCK
from oualimp.modules.customers import (
    Customer,
    CustomerKind,
    ImportRow,
    ParsedFile,
    RowError,
    import_customers,
    parse_customer_csv,
)
from oualimp.modules.identity import CurrentUser, Role

CSV = (
    "N°Client;Nom/Prénom;Entreprise;Téléphone;Solde;Dette;Dette max\n"
    "C001;;Sarl Atlas;0550 12 34 56;12 500,00;0;50 000\n"
    "C002;Amine B.;;;0;2500;0\n"
    "C003;Nadia K.;;;300;300;\n"
)


@pytest.fixture
def admin_user(db) -> CurrentUser:
    u = make_user(db, username="importer", role=Role.ADMIN)
    return CurrentUser(id=u.id, username=u.username, full_name=u.full_name, role=Role.ADMIN, plant_ids=frozenset())


def _rows() -> list[ImportRow]:
    p = parse_customer_csv(CSV.encode())
    assert p.errors == []
    return p.rows


def test_parse_excel_semicolon_cp1252():
    p = parse_customer_csv(CSV.encode("cp1252"))
    assert p.errors == []
    a, b, c = p.rows
    assert (a.line, a.legacy_number, a.kind, a.company_name, a.name, a.phone) == (
        2, "C001", CustomerKind.BUSINESS, "Sarl Atlas", None, "0550 12 34 56")
    assert (a.credit_limit, a.opening_balance) == (Decimal("50000.00"), Decimal("12500.00"))
    assert (b.kind, b.name, b.company_name, b.opening_balance) == (
        CustomerKind.INDIVIDUAL, "Amine B.", None, Decimal("-2500.00"))
    assert (c.opening_balance, c.credit_limit) == (Decimal("0.00"), Decimal("0.00"))


def test_parse_utf8_bom_and_commas():
    raw = ("﻿numero,nom,entreprise,solde,dette,dette max\n"
           'C1,Ali,,"12 500.00",0,"1,000.50"\n').encode("utf-8")
    p = parse_customer_csv(raw)
    assert p.errors == []
    assert (p.rows[0].opening_balance, p.rows[0].credit_limit) == (Decimal("12500.00"), Decimal("1000.50"))


@pytest.mark.parametrize(
    "text, expected",
    [("12,5", "12.50"), ("1.234,50", "1234.50"), ("1,234.50", "1234.50"), ("", "0.00"), ("7", "7.00")],
)
def test_parse_amount_formats(text, expected):
    p = parse_customer_csv(f"numero;nom;solde;dette;dette max\nC1;Ali;{text};;\n".encode())
    assert p.errors == []
    assert p.rows[0].opening_balance == Decimal(expected)


def test_parse_row_errors_name_lines():
    raw = "numero;nom;solde;dette;dette max\nC1;Ali;-5;;\nC2;Bob;abc;;\nC1;Dup;0;;\n;NoNum;0;;\nC4;Ok;1,234;;\n".encode()
    p = parse_customer_csv(raw)
    assert p.errors == [
        RowError(2, "amount_invalid", "solde"),
        RowError(3, "amount_invalid", "solde"),
        RowError(4, "numero_duplicate", "C1"),
        RowError(5, "numero_required"),
        RowError(6, "amount_invalid", "solde"),
    ]
    assert p.rows == []


def test_parse_missing_numero_column():
    p = parse_customer_csv(b"nom;solde;dette;dette max\nAli;0;0;0\n")
    assert p.errors == [RowError(1, "column_missing", "numero")]


def test_parse_unrecognised_amount_headers_are_missing_columns():
    # "Solde (DA)" is not a known header: its amounts must not silently become 0.
    p = parse_customer_csv("N°Client;Nom;Solde (DA);Dette (DA);Dette max\nC1;Ali;1000;0;0\n".encode())
    assert p.errors == [RowError(1, "column_missing", "solde"), RowError(1, "column_missing", "dette")]
    assert p.rows == []


def test_parse_errors_name_the_physical_line_after_a_multi_line_cell():
    # Excel writes a cell typed with Alt+Enter as a quoted field spanning lines.
    raw = 'numero;nom;solde;dette;dette max\nC1;"Ali\nBen";0;0;0\nC2;Bob;abc;0;0\n'.encode()
    p = parse_customer_csv(raw)
    assert p.errors == [RowError(4, "amount_invalid", "solde")]


def test_parse_rows_keep_their_physical_line():
    raw = 'numero;nom;solde;dette;dette max\r\nC1;"Ali\r\nBen";0;0;0\r\n\r\nC2;Bob;0;0;0\r\n'.encode()
    p = parse_customer_csv(raw)
    assert p.errors == []
    assert [(r.line, r.name) for r in p.rows] == [(2, "Ali\r\nBen"), (5, "Bob")]


@pytest.mark.parametrize("byte", [b"\x81", b"\x8d", b"\x8f", b"\x90", b"\x9d"])
def test_parse_bytes_undefined_in_cp1252_are_an_encoding_error(byte):
    p = parse_customer_csv(b"numero;nom;solde;dette;dette max\nC1;Al" + byte + b";0;0;0\n")
    assert p == ParsedFile([], [RowError(0, "encoding_invalid")])


def test_parse_numero_longer_than_the_column_names_the_line():
    raw = f"numero;nom;solde;dette;dette max\nC1;Ali;0;0;0\n{'9' * 21};Bob;0;0;0\n{'8' * 20};Eve;0;0;0\n".encode()
    p = parse_customer_csv(raw)
    assert p.errors == [RowError(3, "numero_invalid", "9" * 21)]


@pytest.mark.parametrize("field, column", [("solde", 0), ("dette", 1), ("dette_max", 2)])
def test_parse_amount_too_large_for_the_column_names_the_line(field, column):
    amounts = ["0", "0", "0"]
    amounts[column] = "1 000 000 000 000"
    raw = f"numero;nom;solde;dette;dette max\nC1;Ali;{';'.join(amounts)}\n".encode()
    p = parse_customer_csv(raw)
    assert p.errors == [RowError(2, "amount_invalid", field)]


def test_parse_two_headers_for_one_field_are_refused():
    p = parse_customer_csv("numero;Nom;Nom/Prénom;solde;dette;dette max\nC1;Ali;Bob;0;0;0\n".encode())
    assert p == ParsedFile([], [RowError(1, "column_duplicate", "nom")])


def test_import_of_the_largest_values_the_columns_hold(db, admin_user):
    biggest = "999 999 999 999,99"
    raw = f"numero;nom;solde;dette;dette max\n{'9' * 20};Ali;{biggest};0;{biggest}\n".encode()
    p = parse_customer_csv(raw)
    assert p.errors == []
    report = import_customers(db, p.rows, admin_user)
    assert (report.created, report.errors, report.opening_total) == (1, [], Decimal("999999999999.99"))


def test_import_creates_customers_and_opening_balances(db, admin_user):
    report = import_customers(db, _rows(), admin_user)
    assert (report.created, report.skipped, report.errors, report.opening_total) == (3, [], [], Decimal("10000.00"))
    atlas = db.scalar(select(Customer).where(Customer.legacy_number == "C001"))
    assert (atlas.kind, atlas.phone, atlas.credit_limit) == (CustomerKind.BUSINESS, "0550123456", Decimal("50000.00"))
    assert balance(db, atlas.id) == Decimal("12500.00")
    amine = db.scalar(select(Customer).where(Customer.legacy_number == "C002"))
    entries = db.scalars(select(AccountEntry).where(AccountEntry.customer_id == amine.id)).all()
    assert [(e.kind, e.amount, e.label) for e in entries] == [(EntryKind.OPENING_BALANCE, Decimal("-2500.00"), "ANC-C002")]
    nadia = db.scalar(select(Customer).where(Customer.legacy_number == "C003"))
    assert db.scalars(select(AccountEntry).where(AccountEntry.customer_id == nadia.id)).all() == []


def test_import_is_rerunnable(db, admin_user):
    import_customers(db, _rows(), admin_user)
    n_entries = len(db.scalars(select(AccountEntry)).all())
    report = import_customers(db, _rows(), admin_user)
    assert (report.created, report.skipped, report.opening_total) == (0, ["C001", "C002", "C003"], Decimal("0.00"))
    assert len(db.scalars(select(AccountEntry)).all()) == n_entries


def test_import_reports_invalid_rows(db, admin_user):
    rows = parse_customer_csv(CSV.replace("0550 12 34 56", "12").encode()).rows
    report = import_customers(db, rows, admin_user)
    assert report.errors == [RowError(2, "phone_invalid")]
    assert report.created == 2


def test_import_audits(db, admin_user):
    import_customers(db, _rows(), admin_user)
    events = db.scalars(select(AuditEvent).order_by(AuditEvent.seq)).all()
    per_customer = [e for e in events if e.action == "customer.imported"]
    assert [e.data["numero"] for e in per_customer] == ["C001", "C002", "C003"]
    assert per_customer[1].data["opening_balance"] == "-2500.00"
    summary = [e for e in events if e.action == "customers.imported"]
    assert len(summary) == 1
    assert summary[0].data == {"created": 3, "skipped": 0, "opening_total": "10000.00"}
    assert summary[0].actor_name == "importer"


def holds_audit_chain_lock(db) -> bool:
    """Whether this session's transaction holds the advisory lock every audit write takes."""
    return db.scalar(
        text(
            "select count(*) > 0 from pg_locks where locktype = 'advisory' and pid = pg_backend_pid()"
            " and ((classid::bigint << 32) | objid::bigint) = :k"
        ),
        {"k": _CHAIN_LOCK},
    )


def test_dry_run_reports_like_the_real_import_without_auditing_or_taking_the_chain_lock(db, admin_user):
    rows = parse_customer_csv(CSV.replace("0550 12 34 56", "12").encode()).rows  # one invalid row too
    events_before = db.scalar(select(func.count()).select_from(AuditEvent))

    trial = import_customers(db, rows, admin_user, dry_run=True)

    assert (trial.created, trial.skipped, trial.opening_total) == (2, [], Decimal("-2500.00"))
    assert trial.errors == [RowError(2, "phone_invalid")]
    assert not holds_audit_chain_lock(db)
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == events_before
    # It undid its own writes: there is nothing left for a careless caller to commit.
    assert db.scalars(select(Customer)).all() == []
    assert db.scalars(select(AccountEntry)).all() == []

    real = import_customers(db, rows, admin_user)
    assert real == trial
    assert holds_audit_chain_lock(db)  # the check above can tell


def test_dry_run_sees_customers_already_imported(db, admin_user):
    import_customers(db, _rows(), admin_user)
    trial = import_customers(db, _rows(), admin_user, dry_run=True)
    assert (trial.created, trial.skipped) == (0, ["C001", "C002", "C003"])
    assert len(db.scalars(select(Customer)).all()) == 3


def test_search_matches_legacy_number(db, admin_user):
    import_customers(db, _rows(), admin_user)
    agent = client_as(db, Role.COMMERCIAL_AGENT)
    found = agent.get("/api/customers?q=c00").json()
    assert sorted(c["legacy_number"] for c in found) == ["C001", "C002", "C003"]
