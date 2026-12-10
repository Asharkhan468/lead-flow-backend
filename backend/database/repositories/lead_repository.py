"""Organization-scoped lead persistence using Supabase and RLS."""

from typing import Any
from uuid import UUID

from postgrest import ReturnMethod
from supabase import Client

from backend.database.repositories.base_repository import BaseRepository, SupabaseClient
from backend.utils.exceptions import DatabaseOperationError


SORTABLE_COLUMNS = {
    "created_at",
    "updated_at",
    "full_name",
    "email",
    "company_name",
    "status",
    "lead_score",
    "priority",
}


def escape_ilike(value: str) -> str:
    return value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class LeadRepository(BaseRepository):
    table_name = "leads"

    def __init__(
        self,
        client: SupabaseClient,
        access_token: str,
        trusted_client: SupabaseClient | Client | None = None,
    ) -> None:
        super().__init__(client)
        self.access_token = access_token
        self.trusted_client = trusted_client
        try:
            client.postgrest.auth(access_token)
        except AttributeError:
            pass

    def _trusted_client(self) -> SupabaseClient | Client:
        if self.trusted_client is None:
            raise DatabaseOperationError(
                "Trusted database writes are not configured"
            )
        return self.trusted_client

    def create(self, organization_id: UUID, values: dict[str, Any]) -> dict[str, Any]:
        payload = {**values, "organization_id": str(organization_id)}
        try:
            result = self.execute(
                self._trusted_client()
                .table(self.table_name)
                .insert(payload)
                .select("*")
            )
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        if not result:
            raise DatabaseOperationError("Lead was not created")
        return result[0]

    def get_by_id(self, organization_id: UUID, lead_id: UUID) -> dict[str, Any] | None:
        try:
            operation = (
                self._table()
                .select("*")
                .eq("organization_id", str(organization_id))
                .eq("id", str(lead_id))
                .limit(1)
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None

    def get_user_by_id(self, organization_id: UUID, user_id: UUID) -> dict[str, Any] | None:
        try:
            operation = (
                self.client.table("users")
                .select("id,organization_id,is_active")
                .eq("organization_id", str(organization_id))
                .eq("id", str(user_id))
                .eq("is_active", True)
                .limit(1)
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None

    def list(
        self,
        *,
        organization_id: UUID,
        assigned_to: UUID | None,
        page: int,
        page_size: int,
        sort_by: str,
        sort_order: str,
        search: str | None,
        status: str | None,
        industry: str | None,
        source: str | None,
        company_name: str | None,
        priority: str | None = None,
        created_from: str | None = None,
        created_to: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            operation = (
                self._table()
                .select("*", count="exact")
                .eq("organization_id", str(organization_id))
            )
            if assigned_to is not None:
                operation = operation.eq("assigned_to", str(assigned_to))
            if status:
                operation = operation.eq("status", status)
            if industry:
                operation = operation.ilike("industry", f"%{escape_ilike(industry)}%")
            if source:
                operation = operation.ilike("lead_source", f"%{escape_ilike(source)}%")
            if company_name:
                operation = operation.ilike("company_name", f"%{escape_ilike(company_name)}%")
            if priority:
                operation = operation.eq("priority", priority)
            if created_from:
                operation = operation.gte("created_at", f"{created_from}T00:00:00Z")
            if created_to:
                operation = operation.lte("created_at", f"{created_to}T23:59:59Z")
            if search:
                term = escape_ilike(search)
                pattern = f"%{term}%"
                operation = operation.or_(
                    f"full_name.ilike.{pattern},email.ilike.{pattern},"
                    f"phone.ilike.{pattern},company_name.ilike.{pattern},"
                    f"industry.ilike.{pattern},website.ilike.{pattern}"
                )
            operation = operation.order(
                sort_by,
                desc=sort_order == "desc",
            )
            start = (page - 1) * page_size
            operation = operation.range(start, start + page_size - 1)
            response = operation.execute()
        except Exception as exc:
            raise DatabaseOperationError("Database operation failed") from exc

        data = getattr(response, "data", None) or []
        count = getattr(response, "count", None)
        return data, int(count if count is not None else len(data))

    def update(
        self,
        organization_id: UUID,
        lead_id: UUID,
        values: dict[str, Any],
    ) -> dict[str, Any] | None:
        try:
            operation = (
                self._trusted_client()
                .table(self.table_name)
                .update(values)
                .eq("organization_id", str(organization_id))
                .eq("id", str(lead_id))
                .select("*")
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None

    def update_score_fields(
        self,
        organization_id: UUID,
        lead_id: UUID,
        *,
        lead_score: int,
        priority: str,
    ) -> dict[str, Any] | None:
        try:
            operation = (
                self._trusted_client()
                .table(self.table_name)
                .update({
                    "lead_score": lead_score,
                    "priority": priority,
                })
                .eq("organization_id", str(organization_id))
                .eq("id", str(lead_id))
                .select("*")
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return result[0] if result else None

    def delete(self, organization_id: UUID, lead_id: UUID) -> bool:
        try:
            operation = (
                self._table()
                .delete()
                .eq("organization_id", str(organization_id))
                .eq("id", str(lead_id))
                .select("id")
            )
            result = self.execute(operation)
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Database operation failed") from exc
        return bool(result)

    def find_duplicates(
        self,
        organization_id: UUID,
        *,
        email: str,
        phone: str | None,
        website: str | None,
    ) -> list[dict[str, Any]]:
        return self._find_duplicates_with_client(
            self._trusted_client(),
            organization_id,
            email=email,
            phone=phone,
            website=website,
            assigned_to=None,
        )

    def find_visible_duplicates(
        self,
        organization_id: UUID,
        *,
        email: str,
        phone: str | None,
        website: str | None,
        assigned_to: UUID | None = None,
    ) -> list[dict[str, Any]]:
        return self._find_duplicates_with_client(
            self.client,
            organization_id,
            email=email,
            phone=phone,
            website=website,
            assigned_to=assigned_to,
        )

    def _duplicate_query(
        self,
        client: SupabaseClient | Client,
        organization_id: UUID,
        assigned_to: UUID | None,
    ) -> Any:
        query = (
            client.table(self.table_name)
            .select("*")
            .eq("organization_id", str(organization_id))
        )
        if assigned_to is not None:
            query = query.eq("assigned_to", str(assigned_to))
        return query

    def _find_duplicates_with_client(
        self,
        client: SupabaseClient | Client,
        organization_id: UUID,
        *,
        email: str,
        phone: str | None,
        website: str | None,
        assigned_to: UUID | None,
    ) -> list[dict[str, Any]]:
        matches: dict[str, dict[str, Any]] = {}
        normalized_email = email.strip().lower()
        try:
            result = self.execute(
                self._duplicate_query(client, organization_id, assigned_to)
                .ilike("email", f"%{escape_ilike(normalized_email)}%")
                .limit(20)
            )
            for row in result:
                if str(row.get("email", "")).strip().lower() == normalized_email:
                    matches[str(row["id"])] = row

            if phone:
                digits = "".join(character for character in phone if character.isdigit())
                result = self.execute(
                    self._duplicate_query(client, organization_id, assigned_to)
                    .limit(100)
                )
                for row in result:
                    row_phone = "".join(character for character in str(row.get("phone", "")) if character.isdigit())
                    if row_phone and row_phone == digits:
                        matches[str(row["id"])] = row

            if website:
                normalized_domain = website.strip().lower().rstrip("/")
                result = self.execute(
                    self._duplicate_query(client, organization_id, assigned_to)
                    .ilike("website", f"%{escape_ilike(normalized_domain)}%")
                    .limit(20)
                )
                for row in result:
                    if str(row.get("website", "")).strip().lower().rstrip("/") == normalized_domain:
                        matches[str(row["id"])] = row
        except Exception as exc:
            raise DatabaseOperationError("Database operation failed") from exc
        return list(matches.values())

    def record_activity(
        self,
        organization_id: UUID,
        lead_id: UUID,
        actor_id: UUID,
        event_type: str,
        description: str,
        details: dict[str, Any],
    ) -> None:
        try:
            self.execute(
                self._trusted_client()
                .table("activities")
                .insert({
                    "organization_id": str(organization_id),
                    "lead_id": str(lead_id),
                    "actor_id": str(actor_id),
                    "event_type": event_type,
                    "description": description,
                    "details": details,
                }, returning=ReturnMethod.minimal)
            )
        except Exception as exc:
            if isinstance(exc, DatabaseOperationError):
                raise
            raise DatabaseOperationError("Activity tracking failed") from exc
