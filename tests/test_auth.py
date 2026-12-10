"""Authentication and centralized authorization tests."""

from uuid import uuid4

import pytest

from backend.auth.password_policy import validate_password
from backend.auth.permissions import require_permission
from backend.models.auth import RegisterRequest
from backend.models.user import UserRole
from backend.utils.exceptions import AuthorizationError, ValidationError


def test_registration_schema_rejects_extra_fields() -> None:
    with pytest.raises(Exception):
        RegisterRequest(
            email="user@example.com",
            password="StrongPass1",
            role="owner",
        )


def test_password_policy() -> None:
    validate_password("StrongPass12", 12)


@pytest.mark.parametrize("password", ["short", "alllowercase1", "ALLUPPERCASE1", "NoDigitsHere"])
def test_weak_password_rejected(password: str) -> None:
    with pytest.raises(ValidationError):
        validate_password(password, 12)


@pytest.mark.parametrize(
    ("role", "permission"),
    [
        (UserRole.OWNER, "manage_organization"),
        (UserRole.ADMIN, "manage_members"),
        (UserRole.MANAGER, "manage_automation"),
        (UserRole.SALES_REP, "create_leads"),
        (UserRole.SALES_AGENT, "view_assigned_leads"),
    ],
)
def test_permission_allowlist(role: UserRole, permission: str) -> None:
    require_permission(role.value, permission)


@pytest.mark.parametrize(
    ("role", "permission"),
    [
        (UserRole.SALES_REP, "manage_organization"),
        (UserRole.MANAGER, "manage_organization"),
        (UserRole.SALES_AGENT, "view_all_leads"),
    ],
)
def test_permission_denial(role: UserRole, permission: str) -> None:
    with pytest.raises(AuthorizationError):
        require_permission(role.value, permission)
