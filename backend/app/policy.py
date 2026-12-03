"""Role gate. Deny by default: a role gains a permission only when it is listed here.

The tool gate that refuses unsafe agent calls lives in ``target/world.py``. This module only decides who
may start runs and read operator metrics.
"""

from .contracts import DomainError, Principal, Role

ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    "viewer": frozenset({"read"}),
    "engineer": frozenset({"read", "run"}),
    "operator": frozenset({"read", "run", "metrics"}),
}


def allowed(principal: Principal, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal.role, frozenset())


def authorize(principal: Principal, permission: str) -> None:
    if not allowed(principal, permission):
        raise DomainError(403, "ROLE_NOT_PERMITTED", f"Role {principal.role} may not {permission}")
