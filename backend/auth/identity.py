"""Trusted public-user identity lookup and request-scoped context."""

from typing import Any
from uuid import UUID

from supabase import Client

from backend.models.auth import AuthenticatedUser
from backend.utils.exceptions import (
    AccountDisabledError,
    AuthenticationError,
    DatabaseOperationError,
)


class IdentityService:
    def __init__(self, client: Client) -> None:
        self.client = client

    def for_user(self, token: str, auth_user_id: UUID) -> AuthenticatedUser:
        try:
            self.client.postgrest.auth(token)
            response = (
                self.client.table("users")
                .select("id,organization_id,email,role,is_active")
                .eq("id", str(auth_user_id))
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise DatabaseOperationError("Database operation failed") from exc

        rows: list[dict[str, Any]] = getattr(response, "data", None) or []
        if not rows:
            raise AuthenticationError("User account is not available")

        row = rows[0]
        if not row.get("is_active"):
            raise AccountDisabledError("Account is disabled")

        try:
            return AuthenticatedUser(
                id=UUID(str(row["id"])),
                email=row["email"],
                organization_id=UUID(str(row["organization_id"])),
                role=row["role"],
                is_active=bool(row["is_active"]),
            )
        except Exception as exc:
            raise AuthenticationError("User account is not available") from exc
