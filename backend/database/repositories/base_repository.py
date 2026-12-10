"""Reusable typed Supabase repository foundation."""

from typing import Any, Protocol

from backend.utils.exceptions import DatabaseOperationError


class SupabaseClient(Protocol):
    """Minimal Supabase client interface for repository testing."""

    def table(self, table_name: str) -> Any:
        """Return a table query builder."""

    def rpc(self, function_name: str, params: dict[str, Any]) -> Any:
        """Call a PostgreSQL function through PostgREST."""


class BaseRepository:
    """Base class for repositories that use the caller's Supabase client."""

    table_name: str

    def __init__(self, client: SupabaseClient) -> None:
        self.client = client

    def _table(self) -> Any:
        return self.client.table(self.table_name)

    def execute(self, operation: Any) -> list[dict[str, Any]]:
        """Execute a query builder and normalize common Supabase failures."""
        try:
            response = operation.execute()
            if hasattr(response, "data"):
                return response.data or []
            return []
        except DatabaseOperationError:
            raise
        except Exception as exc:
            raise DatabaseOperationError("Database operation failed") from exc
