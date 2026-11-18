"""Operator commands. Usage: `uv run oualimp create-admin --username U --full-name N [--password P]`."""

import argparse
import getpass
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy.orm import Session

from oualimp.db import get_sessionmaker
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
    args = parser.parse_args(argv)

    password = args.password if args.password is not None else _read_password()
    if password is None:
        return 1

    factory = session_factory or get_sessionmaker()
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
