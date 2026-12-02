from functools import cache
from importlib.resources import files

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256  # login accepts at most this; account creation must not exceed it

_hasher = PasswordHasher()  # argon2id with library defaults


def hash_password(raw: str) -> str:
    return _hasher.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, raw)
    except (VerificationError, InvalidHashError):
        return False


@cache
def _common_passwords() -> frozenset[str]:
    """`common_passwords.txt`: the 20,000 most frequent passwords of 10+ characters in SecLists'
    Pwdb_top-1000000.txt (MIT licence), lowercased, one per line. Shorter ones are refused by length."""
    return frozenset(files(__package__).joinpath("common_passwords.txt").read_text(encoding="utf-8").splitlines())


def is_common_password(raw: str) -> bool:
    """On the bundled list of leaked passwords, ignoring case. Checked offline."""
    return raw.lower() in _common_passwords()
