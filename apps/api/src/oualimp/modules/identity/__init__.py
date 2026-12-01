"""Identity: users, roles, Plants and sessions. Public interface of the module."""

from oualimp.modules.identity.api_admin import router as admin_router
from oualimp.modules.identity.api_auth import register_logout_hook
from oualimp.modules.identity.api_auth import router as auth_router
from oualimp.modules.identity.ceilings import get_role_ceiling
from oualimp.modules.identity.deps import CurrentUser, ensure_plant_access, get_current_user, require_roles
from oualimp.modules.identity.models import Plant, Role, RoleCeiling, User
from oualimp.modules.identity.passwords import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    verify_password,
)
from oualimp.modules.identity.plants import get_plant
from oualimp.modules.identity.service import IdentityError, acting_admin, create_admin, normalize_username
from oualimp.modules.identity.sessions import COOKIE_NAME as SESSION_COOKIE
from oualimp.modules.identity.sessions import UserSession, revoke_user_sessions

__all__ = [
    "MAX_PASSWORD_LENGTH",
    "SESSION_COOKIE",
    "MIN_PASSWORD_LENGTH",
    "CurrentUser",
    "IdentityError",
    "acting_admin",
    "create_admin",
    "ensure_plant_access",
    "get_plant",
    "get_role_ceiling",
    "Plant",
    "Role",
    "RoleCeiling",
    "User",
    "UserSession",
    "admin_router",
    "auth_router",
    "require_roles",
    "get_current_user",
    "hash_password",
    "normalize_username",
    "register_logout_hook",
    "revoke_user_sessions",
    "verify_password",
]
