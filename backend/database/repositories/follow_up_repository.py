"""Organization-scoped persistence for email follow-up drafts."""

from typing import Any
from uuid import UUID

from supabase import Client

from backend.database.repositories.base_repository import BaseRepository, SupabaseClient
from backend.utils.exceptions import DatabaseOperationError


class FollowUpRepository(BaseRepository):
    """Organization-scoped persistence for email_drafts follow-up workflow."""

    table_name = "email_drafts"

    def __init__(
        self,
        client: SupabaseClient,
        trusted_client: SupabaseClient | Client | None = None,
    ) -> None:
        super().__init__(client)
        self.trusted_client = trusted_client

    def _trusted_client(self) -> SupabaseClient | Client:
        if self.trusted_client is None:
            raise DatabaseOperationError(
                "Trusted database writes are not configured"
            )
        return self.trusted_client

    def create_draft(
        self,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .insert(values)
            .select("*")
        )
        if not result:
            raise DatabaseOperationError("Follow-up draft was not created")
        return result[0]

    def get_draft(
        self,
        organization_id: UUID,
        draft_id: UUID,
    ) -> dict[str, Any] | None:
        result = self.execute(
            self.client.table(self.table_name)
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .limit(1)
        )
        return result[0] if result else None

    def list_drafts(
        self,
        organization_id: UUID,
        lead_id: UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        operation = (
            self.client.table(self.table_name)
            .select("*", count="exact")
            .eq("organization_id", str(organization_id))
            .order("created_at", desc=True)
        )
        if lead_id is not None:
            operation = operation.eq("lead_id", str(lead_id))
        if status is not None:
            operation = operation.eq("status", status)
        start = (page - 1) * page_size
        operation = operation.range(start, start + page_size - 1)
        response = operation.execute()
        data = getattr(response, "data", None) or []
        count = getattr(response, "count", None)
        return data, int(count if count is not None else len(data))

    def update_draft(
        self,
        organization_id: UUID,
        draft_id: UUID,
        values: dict[str, Any],
    ) -> dict[str, Any] | None:
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update(values)
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .select("*")
        )
        return result[0] if result else None

    def approve_draft(
        self,
        organization_id: UUID,
        draft_id: UUID,
        approved_by: UUID,
    ) -> dict[str, Any] | None:
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update({
                "status": "approved",
                "approved_by": str(approved_by),
                "approved_at": None,
            })
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .eq("status", "draft")
            .select("*")
        )
        return result[0] if result else None

    def reject_draft(
        self,
        organization_id: UUID,
        draft_id: UUID,
        reason: str | None = None,
    ) -> dict[str, Any] | None:
        values: dict[str, Any] = {"status": "rejected"}
        if reason is not None:
            values["error_details"] = {"rejection_reason": reason}
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update(values)
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .in_("status", ("draft", "pending_review"))
            .select("*")
        )
        return result[0] if result else None

    def mark_sent(
        self,
        organization_id: UUID,
        draft_id: UUID,
        provider_message_id: str | None = None,
        simulated: bool = False,
    ) -> dict[str, Any] | None:
        status_value = "simulated" if simulated else "sent"
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update({
                "status": status_value,
                "sent_at": None,
                "provider_message_id": provider_message_id,
            })
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .eq("status", "approved")
            .select("*")
        )
        return result[0] if result else None

    def mark_failed(
        self,
        organization_id: UUID,
        draft_id: UUID,
        error: str,
    ) -> dict[str, Any] | None:
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update({
                "status": "failed",
                "error_details": {"send_error": error},
            })
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .eq("status", "approved")
            .select("*")
        )
        return result[0] if result else None

    def update_schedule(
        self,
        organization_id: UUID,
        draft_id: UUID,
        next_follow_up_date: str,
    ) -> dict[str, Any] | None:
        result = self.execute(
            self._trusted_client()
            .table(self.table_name)
            .update({"next_follow_up_date": next_follow_up_date})
            .eq("organization_id", str(organization_id))
            .eq("id", str(draft_id))
            .select("*")
        )
        return result[0] if result else None

    def get_stats(
        self,
        organization_id: UUID,
    ) -> dict[str, int]:
        result = self.execute(
            self.client.table(self.table_name)
            .select("status")
            .eq("organization_id", str(organization_id))
        )
        stats: dict[str, int] = {
            "total_drafts": 0,
            "pending_review": 0,
            "approved": 0,
            "sent": 0,
            "simulated": 0,
            "rejected": 0,
            "failed": 0,
        }
        for row in result:
            stats["total_drafts"] += 1
            status = row.get("status", "draft")
            if status in stats:
                stats[status] += 1
        return stats
