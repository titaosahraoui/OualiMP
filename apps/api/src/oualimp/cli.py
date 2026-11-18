"""Operator commands. Usage: `uv run oualimp create-admin --username U --full-name N [--password P]`."""

import argparse
import getpass
import os
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager

from psycopg import sql
from sqlalchemy import create_engine, pool
from sqlalchemy.orm import Session

from oualimp.config import get_settings

from oualimp.db import get_sessionmaker
from oualimp.modules.audit import count_events, head, verify_chain
from oualimp.modules.identity import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, IdentityError, create_admin

MESSAGES = {
    "username_taken": "error: a user with this username already exists",
    "username_invalid": "error: username must be 2-64 characters: a-z, 0-9, dot, underscore, hyphen",
    "password_too_short": f"error: password must be at least {MIN_PASSWORD_LENGTH} characters",
    "password_too_long": f"error: password must be at most {MAX_PASSWORD_LENGTH} characters",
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
    commands.add_parser("audit-verify", help="check that the audit trail has not been altered")
    commands.add_parser("set-app-db-password", help="set the login password of the application database role")
    args = parser.parse_args(argv)
    if args.command == "set-app-db-password":
        return _set_app_db_password()
    factory = session_factory or get_sessionmaker()

    if args.command == "audit-verify":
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
