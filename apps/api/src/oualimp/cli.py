"""Operator commands. Usage: `uv run oualimp create-admin --username U --full-name N [--password P]`,
`uv run oualimp seed` (development data)."""

import argparse
import getpass
import os
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager

from psycopg import sql
from sqlalchemy import create_engine, pool
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from oualimp.config import get_settings

from oualimp.db import get_sessionmaker
from oualimp.modules.audit import count_events, head, verify_chain
from oualimp.modules.customers import import_customers, parse_customer_csv
from oualimp.modules.identity import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    IdentityError,
    acting_admin,
    create_admin,
)

MESSAGES = {
    "username_taken": "error: a user with this username already exists",
    "username_invalid": "error: username must be 2-64 characters: a-z, 0-9, dot, underscore, hyphen",
    "password_too_short": f"error: password must be at least {MIN_PASSWORD_LENGTH} characters",
    "password_too_long": f"error: password must be at most {MAX_PASSWORD_LENGTH} characters",
    "password_common": "error: password is too common (found in leaked-password lists)",
}


def _read_password() -> str | None:
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        print("error: passwords do not match", file=sys.stderr)
        return None
    return first


def _set_app_db_password() -> int:
    """Give the application role its login password (run with the owner's connection)."""
    password = os.environ.get("OUALIMP_DB_PASSWORD")
    if not password:
        print("error: OUALIMP_DB_PASSWORD is not set", file=sys.stderr)
        return 1
    settings = get_settings()
    engine = create_engine(settings.migration_database_url or settings.database_url, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            raw = conn.connection.driver_connection
            raw.execute(sql.SQL("alter role oualimp_app login password {}").format(sql.Literal(password)))
            raw.commit()
    finally:
        engine.dispose()
    print("Application database role password set")
    return 0


def _import_customers(db: Session, path: str, by: str, commit: bool) -> int:
    """Customers + Opening Balances from the old system's CSV. Everything or nothing; dry run unless `commit`."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        print(f"error: cannot read {path}: {e.strerror}", file=sys.stderr)
        return 2
    try:
        actor = acting_admin(db, by)
    except IdentityError:
        print("error: --by must name an active Admin", file=sys.stderr)
        return 1
    parsed = parse_customer_csv(raw)
    errors = parsed.errors
    report = None
    if not errors:
        report = import_customers(db, parsed.rows, actor, dry_run=not commit)
        errors = report.errors
    for err in errors:
        print(f"line {err.line}: {err.code} {err.detail}".rstrip(), file=sys.stderr)
    if errors:
        db.rollback()
        print(f"{len(errors)} error(s): nothing written", file=sys.stderr)
        return 1
    assert report is not None
    if report.skipped:
        print(f"skipped (already imported): {', '.join(report.skipped)}")
    if commit:
        db.commit()
        print(f"{report.created} created, opening total {report.opening_total}")
    else:
        db.rollback()
        print(f"{report.created} to create, opening total {report.opening_total}")
        print("dry run: nothing written (add --commit to import)")
    return 0


def _audit_verify(factory: Callable[[], AbstractContextManager[Session]]) -> int:
    with factory() as db:
        broken = verify_chain(db)
        if broken is not None:
            print(f"error: audit trail altered at event {broken}", file=sys.stderr)
            return 1
        print(f"{count_events(db)} events, chain intact")
        if (h := head(db)) is not None:
            # Record this outside the database (e.g. with each backup) and compare later:
            # it is what reveals newest events being removed or the tail being rewritten.
            print(f"head: #{h[0]} {h[1]}")
    return 0


def _gen_vapid_keys() -> int:
    """A new Web Push key pair, ready for .env: the public key is what browsers subscribe with (base64url,
    uncompressed P-256 point), the private key is the raw 32-byte secret in base64url, which pywebpush accepts."""
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid02, b64urlencode

    vapid = Vapid02()
    vapid.generate_keys()
    private = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    public = vapid.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    print(f"OUALIMP_VAPID_PUBLIC_KEY={b64urlencode(public)}")
    print(f"OUALIMP_VAPID_PRIVATE_KEY={b64urlencode(private)}")
    return 0


def _seed(db: Session) -> int:
    from oualimp.seed import PASSWORD, AlreadySeeded, seed

    try:
        lines = seed(db)
    except AlreadySeeded:
        db.rollback()
        print("error: the database is already seeded (Plant BLD exists)", file=sys.stderr)
        return 1
    db.commit()
    for line in lines:
        print(line)
    print(f"Seed done. Every seeded account's password: {PASSWORD}")
    return 0


def main(
    argv: list[str] | None = None,
    session_factory: Callable[[], AbstractContextManager[Session]] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="oualimp")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="create an Admin account")
    create.add_argument("--username", required=True)
    create.add_argument("--full-name", required=True)
    create.add_argument("--password", help="omit to be prompted (recommended: keeps it out of shell history)")
    verify = commands.add_parser("audit-verify", help="check that the audit trail has not been altered")
    verify.add_argument(
        "--database-url",
        help="check this database instead of the application's (e.g. a restored copy); "
        "a password left out of the URL is read from PGPASSWORD",
    )
    commands.add_parser("set-app-db-password", help="set the login password of the application database role")
    imp = commands.add_parser("import-customers", help="import Customers and Opening Balances from a CSV file")
    imp.add_argument("file", help="CSV saved by Excel (';' or ',' separated)")
    imp.add_argument("--by", required=True, help="username of the Admin running the import (named in the audit trail)")
    imp.add_argument("--commit", action="store_true", help="write the import (default: dry run)")
    commands.add_parser("seed", help="fill a development database with sample data (every kind of transaction)")
    commands.add_parser("gen-vapid-keys", help="print a new VAPID key pair for Web Push notifications")
    args = parser.parse_args(argv)
    if args.command == "gen-vapid-keys":
        return _gen_vapid_keys()
    if args.command == "set-app-db-password":
        return _set_app_db_password()
    factory = session_factory or get_sessionmaker()

    if args.command == "seed":
        with factory() as db:
            return _seed(db)

    if args.command == "import-customers":
        with factory() as db:
            return _import_customers(db, args.file, args.by, args.commit)

    if args.command == "audit-verify":
        if args.database_url is None:
            return _audit_verify(factory)
        engine = create_engine(args.database_url, poolclass=pool.NullPool)
        try:
            return _audit_verify(sessionmaker(bind=engine))
        except OperationalError as e:
            print(f"error: cannot read the database: {str(e.orig).strip().splitlines()[0]}", file=sys.stderr)
            return 1
        finally:
            engine.dispose()

    password = args.password if args.password is not None else _read_password()
    if password is None:
        return 1

    with factory() as db:
        try:
            user = create_admin(db, username=args.username, full_name=args.full_name, password=password)
        except IdentityError as e:
            print(MESSAGES.get(e.code, f"error: {e.code}"), file=sys.stderr)
            return 1
        db.commit()
        print(f"Admin '{user.username}' created")
    return 0


if __name__ == "__main__":
    sys.exit(main())
