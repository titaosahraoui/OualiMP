"""Shared by the concrete API files: who may call what. Error statuses live on `ConcreteError`."""

from fastapi import Depends

from oualimp.modules.identity import Role, require_roles

DESK = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER))
MANAGERS = Depends(require_roles(Role.MANAGER))
TAKERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.MANAGER))
NOTE_VIEWERS = Depends(require_roles(Role.COMMERCIAL_AGENT, Role.CASHIER, Role.MANAGER, Role.GATE_GUARD))
CASHIER_OR_MANAGER = Depends(require_roles(Role.CASHIER, Role.MANAGER))
