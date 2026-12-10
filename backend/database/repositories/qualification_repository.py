"""Organization-scoped persistence for score and analysis history."""

from typing import Any
from uuid import UUID

from supabase import Client

from backend.database.repositories.base_repository import BaseRepository, SupabaseClient
from backend.utils.exceptions import DatabaseOperationError


class QualificationRepository(BaseRepository):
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

    def create_score(self, values: dict[str, Any]) -> dict[str, Any]:
        params = {
            f"p_{key}": values[key]
            for key in (
                "organization_id",
                "lead_id",
                "total_score",
                "priority",
                "criteria_breakdown",
                "scoring_version",
                "is_complete",
            )
        }
        result = self.execute(
            self._trusted_client().rpc("create_lead_score_once", params)
        )
        if not result:
            raise DatabaseOperationError("Lead score was not created")
        return result[0]

    def get_latest_score(
        self,
        organization_id: UUID,
        lead_id: UUID,
    ) -> dict[str, Any] | None:
        result = self.execute(
            self.client.table("lead_scores")
            .select("*")
            .eq("organization_id", str(organization_id))
            .eq("lead_id", str(lead_id))
            .order("created_at", desc=True)
            .limit(1)
        )
        return result[0] if result else None

    def create_analysis(self, values: dict[str, Any]) -> dict[str, Any]:
        result = self.execute(
            self._trusted_client()
            .table("lead_analyses")
            .insert(values)
            .select("*")
        )
        if not result:
            raise DatabaseOperationError("Lead analysis was not created")
        return result[0]

    def update_analysis(
        self,
        organization_id: UUID,
        lead_id: UUID,
        analysis_id: UUID,
        values: dict[str, Any],
    ) -> dict[str, Any] | None:
        result = self.execute(
            self._trusted_client()
            .table("lead_analyses")
            .update(values)
            .eq("organization_id", str(organization_id))
            .eq("lead_id", str(lead_id))
            .eq("id", str(analysis_id))
            .select("*")
        )
        return result[0] if result else None

    def fail_stale_processing(
        self,
        organization_id: UUID,
        lead_id: UUID,
        *,
        created_before: str,
    ) -> None:
        self.execute(
            self._trusted_client()
            .table("lead_analyses")
            .update({
                "analysis_status": "failed",
                "error_code": "analysis_timeout",
            })
            .eq("organization_id", str(organization_id))
            .eq("lead_id", str(lead_id))
            .eq("analysis_status", "processing")
            .lt("created_at", created_before)
        )

    def get_history(
        self,
        organization_id: UUID,
        lead_id: UUID,
        *,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        org_value = str(organization_id)
        lead_value = str(lead_id)
        scores = self.execute(
            self.client.table("lead_scores")
            .select("*")
            .eq("organization_id", org_value)
            .eq("lead_id", lead_value)
            .order("created_at", desc=True)
            .limit(limit)
        )
        analyses = self.execute(
            self.client.table("lead_analyses")
            .select("*")
            .eq("organization_id", org_value)
            .eq("lead_id", lead_value)
            .order("created_at", desc=True)
            .limit(limit)
        )
        return scores, analyses
