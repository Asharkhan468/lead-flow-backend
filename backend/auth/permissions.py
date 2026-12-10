"""Centralized role and permission policy."""

from backend.models.user import UserRole
from backend.utils.exceptions import AuthorizationError


Permission = str

PERMISSIONS: dict[Permission, frozenset[UserRole]] = {
    "manage_organization": frozenset({UserRole.OWNER, UserRole.ADMIN}),
    "manage_members": frozenset({UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER}),
    "view_all_leads": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
    }),
    "view_assigned_leads": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
        UserRole.SALES_REP, UserRole.SALES_AGENT,
    }),
    "create_leads": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
        UserRole.SALES_REP, UserRole.SALES_AGENT,
    }),
    "qualify_leads": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
        UserRole.SALES_REP, UserRole.SALES_AGENT,
    }),
    "assign_leads": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
    }),
    "delete_leads": frozenset({UserRole.OWNER, UserRole.ADMIN}),
    "view_analytics": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
        UserRole.SALES_REP, UserRole.SALES_AGENT,
    }),
    "manage_automation": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
    }),
    "manage_follow_ups": frozenset({
        UserRole.OWNER, UserRole.ADMIN, UserRole.MANAGER,
        UserRole.SALES_REP, UserRole.SALES_AGENT,
    }),
}


def normalize_role(role: str) -> UserRole:
    if role == "sales_agent":
        return UserRole.SALES_AGENT
    return UserRole(role)


def require_permission(role: str, permission: Permission) -> None:
    try:
        normalized = normalize_role(role)
    except ValueError as exc:
        raise AuthorizationError("Permission denied") from exc
    if normalized not in PERMISSIONS.get(permission, frozenset()):
        raise AuthorizationError("Permission denied")
