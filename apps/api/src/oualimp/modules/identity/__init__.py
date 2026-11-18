"""Identity: users, roles, Plants and sessions. Public interface of the module."""

from oualimp.modules.identity.api_auth import router as auth_router
from oualimp.modules.identity.deps import CurrentUser, get_current_user
from oualimp.modules.identity.models import Plant, Role, User
from oualimp.modules.identity.passwords import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    verify_password,
)
from oualimp.modules.identity.service import IdentityError, create_admin, normalize_username
from oualimp.modules.identity.sessions import UserSession, revoke_user_sessions

__all__ = [
    "MAX_PASSWORD_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "CurrentUser",
    "IdentityError",
    "create_admin",
    "Plant",
    "Role",
    "User",
    "UserSession",
    "auth_router",
    "get_current_user",
    "hash_password",
    "normalize_username",
    "revoke_user_sessions",
    "verify_password",
]
