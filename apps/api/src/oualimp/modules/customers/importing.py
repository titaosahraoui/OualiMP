"""Import of Customers and their Opening Balances from the system used before OualiMP (go-live, once).

The file is a CSV saved by Excel: `;` or `,` separated, UTF-8 (with or without BOM) or cp1252, one
header row. The service never commits: the caller writes everything or nothing."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from oualimp.modules.accounts import EntryKind, post_entry
from oualimp.modules.audit import record_event
from oualimp.modules.customers.models import Customer, CustomerKind
from oualimp.modules.customers.schemas import CustomerIn
from oualimp.modules.customers.service import CustomerError, create_customer
from oualimp.modules.identity import CurrentUser
from oualimp.money import CENTS, to_str

ZERO = Decimal("0.00")

# Normalised header (accents stripped, lower case, only a-z0-9) -> field.
_COLUMNS = {
    "numero": "numero", "nclient": "numero",
    "nom": "nom", "nomprenom": "nom",
    "entreprise": "entreprise",
    "telephone": "telephone", "tel": "telephone",
    "nif": "nif",
    "rc": "rc",
    "solde": "solde",
    "dette": "dette",
    "dettemax": "dette_max",
}
_AMOUNTS = ("solde", "dette", "dette_max")
_AMOUNT_OK = re.compile(r"\d+(\.\d{1,2})?")
_SPACES = re.compile(r"[\s  ]")


@dataclass(frozen=True)
class RowError:
    line: int
    code: str
    detail: str = ""


@dataclass(frozen=True)
class ImportRow:
    line: int
    legacy_number: str
    kind: CustomerKind
    name: str | None
    company_name: str | None
    phone: str | None
    nif: str | None
    rc: str | None
    credit_limit: Decimal
    opening_balance: Decimal


@dataclass(frozen=True)
class ParsedFile:
    rows: list[ImportRow]
    errors: list[RowError]


@dataclass(frozen=True)
class ImportReport:
    created: int
    skipped: list[str]
    opening_total: Decimal
    errors: list[RowError]


def _header_key(raw: str) -> str:
    plain = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _amount(text: str) -> Decimal | None:
    """`12 500,00`, `1.234,50`, `1,234.50`, `12,5` -> Decimal; empty -> 0; anything else (incl. negative) -> None."""
    s = _SPACES.sub("", text)
    if not s:
        return ZERO
    if "," in s and "." in s:
        decimal_sep = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if decimal_sep == "," else ",", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    if not _AMOUNT_OK.fullmatch(s):
        return None
    return Decimal(s).quantize(CENTS)


def _text(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def parse_customer_csv(raw: bytes) -> ParsedFile:
    text = _decode(raw)
    first_line = text.splitlines()[0] if text else ""
    reader = csv.reader(io.StringIO(text), delimiter=";" if ";" in first_line else ",")
    header = next(reader, [])
    fields = [_COLUMNS.get(_header_key(h)) for h in header]
    # Amount columns are required too: an unrecognised "Solde (DA)" header must not read as all zeros.
    missing = [RowError(1, "column_missing", f) for f in ("numero", *_AMOUNTS) if f not in fields]
    if missing:
        return ParsedFile([], missing)

    rows: list[ImportRow] = []
    errors: list[RowError] = []
    seen: set[str] = set()
    for line, cells in enumerate(reader, start=2):
        if not any(c.strip() for c in cells):
            continue
        values = {f: c for f, c in zip(fields, cells) if f is not None}
        numero = _text(values.get("numero"))
        if numero is None:
            errors.append(RowError(line, "numero_required"))
            continue
        if numero in seen:
            errors.append(RowError(line, "numero_duplicate", numero))
            continue
        seen.add(numero)
        amounts: dict[str, Decimal] = {}
        for field in _AMOUNTS:
            value = _amount(values.get(field, ""))
            if value is None:
                errors.append(RowError(line, "amount_invalid", field))
                break
            amounts[field] = value
        else:
            company = _text(values.get("entreprise"))
            rows.append(
                ImportRow(
                    line=line,
                    legacy_number=numero,
                    kind=CustomerKind.BUSINESS if company else CustomerKind.INDIVIDUAL,
                    name=_text(values.get("nom")),
                    company_name=company,
                    phone=_text(values.get("telephone")),
                    nif=_text(values.get("nif")),
                    rc=_text(values.get("rc")),
                    credit_limit=amounts["dette_max"],
                    opening_balance=amounts["solde"] - amounts["dette"],
                )
            )
    return ParsedFile([] if errors else rows, errors)


def import_customers(db: Session, rows: list[ImportRow], actor: CurrentUser) -> ImportReport:
    """Create each new Customer with its Credit Limit and Opening Balance. Rows whose legacy number
    already exists are skipped, so a rerun posts nothing twice. Invalid rows are reported, not raised."""
    created = 0
    skipped: list[str] = []
    errors: list[RowError] = []
    opening_total = ZERO
    for row in rows:
        exists = db.scalar(select(func.count(Customer.id)).where(Customer.legacy_number == row.legacy_number))
        if exists:
            skipped.append(row.legacy_number)
            continue
        try:
            with db.begin_nested():
                data = CustomerIn(
                    kind=row.kind,
                    name=row.name,
                    company_name=row.company_name,
                    phone=row.phone,
                    nif=row.nif,
                    rc=row.rc,
                )
                customer = create_customer(db, data, actor)
                customer.legacy_number = row.legacy_number
                customer.credit_limit = row.credit_limit
                db.flush()
                if row.opening_balance != ZERO:
                    post_entry(
                        db,
                        customer_id=customer.id,
                        kind=EntryKind.OPENING_BALANCE,
                        amount=row.opening_balance,
                        actor=actor,
                        label=f"ANC-{row.legacy_number}",
                        note="Import",
                    )
                record_event(
                    db,
                    actor_id=actor.id,
                    actor_name=actor.username,
                    action="customer.imported",
                    entity_type="customer",
                    entity_id=customer.id,
                    data={
                        "numero": row.legacy_number,
                        "credit_limit": to_str(row.credit_limit),
                        "opening_balance": to_str(row.opening_balance),
                    },
                )
        except CustomerError as e:
            errors.append(RowError(row.line, e.code))
            continue
        except ValueError as e:  # CustomerIn validation (e.g. a name longer than the column)
            errors.append(RowError(row.line, "row_invalid", str(e).splitlines()[0]))
            continue
        created += 1
        opening_total += row.opening_balance
    record_event(
        db,
        actor_id=actor.id,
        actor_name=actor.username,
        action="customers.imported",
        entity_type="customer",
        entity_id=None,
        data={"created": created, "skipped": len(skipped), "opening_total": to_str(opening_total)},
    )
    return ImportReport(created=created, skipped=skipped, opening_total=opening_total, errors=errors)
