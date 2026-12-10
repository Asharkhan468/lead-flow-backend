"""Organization repository."""

from typing import Any
from uuid import UUID

from backend.database.repositories.base_repository import BaseRepository
from backend.models.organization import OrganizationCreate, OrganizationUpdate
from backend.utils.exceptions import DatabaseOperationError


class OrganizationRepository(BaseRepository):
    """Organization operations using the caller's RLS-enabled client."""

    table_name = "organizations"

    def get_by_id(self, organization_id: UUID) -> dict[str, Any] | None:
        """Retrieve an organization visible to the current user."""
        try:
            operation = (
                self._table()
                .select("*")
                .eq("id", str(organization_id))
                .limit(1)
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None

    def update(
        self,
        organization_id: UUID,
        values: OrganizationUpdate,
    ) -> dict[str, Any] | None:
        """Update fields allowed for an organization."""
        try:
            payload = values.model_dump(exclude_unset=True, mode="json")
            operation = (
                self._table()
                .update(payload)
                .eq("id", str(organization_id))
                .select("*")
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None
