"""Authorization-aware orchestration for ICP scoring and lead analysis."""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from pydantic import ValidationError as PydanticValidationError

from backend.auth.permissions import require_permission
from backend.config.settings import Settings
from backend.database.repositories.lead_repository import LeadRepository
from backend.database.repositories.qualification_repository import (
    QualificationRepository,
)
from backend.models.auth import AuthenticatedUser
from backend.models.analysis import LeadAnalysis
from backend.models.icp_evidence import ICPEvidence
from backend.models.scoring import ICPScoreResult, LeadScore
from backend.schemas.qualification import (
    GeminiAnalysisOutput,
    QualificationAnalysisResponse,
    QualificationHistoryResponse,
    QualificationScoreResponse,
)
from backend.services.gemini_analysis_service import GeminiAnalysisService
from backend.services.scoring_service import score_icp
from backend.utils.exceptions import (
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    ConflictError,
    DatabaseOperationError,
    ExternalServiceError,
    ResourceNotFoundError,
    ValidationError,
)


class QualificationService:
    def __init__(
        self,
        lead_repository: LeadRepository,
        qualification_repository: QualificationRepository,
        gemini_service: GeminiAnalysisService,
        settings: Settings,
    ) -> None:
        self.lead_repository = lead_repository
        self.qualification_repository = qualification_repository
        self.gemini_service = gemini_service
        self.settings = settings

    def score(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
    ) -> QualificationScoreResponse:
        require_permission(current_user.role, "qualify_leads")
        lead = self._get_authorized_lead(current_user, lead_id)
        score_result = self._calculate_score(lead)
        saved_score = self._save_score(
            current_user.organization_id,
            lead_id,
            score_result,
        )
        self.lead_repository.record_activity(
            current_user.organization_id,
            lead_id,
            current_user.id,
            "lead_score_recalculated",
            "Lead ICP score recalculated",
            {
                "score_id": str(saved_score.id),
                "total_score": saved_score.total_score,
                "fit_classification": (
                    saved_score.fit_classification.value
                    if hasattr(saved_score.fit_classification, "value")
                    else saved_score.fit_classification
                ),
            },
        )
        return QualificationScoreResponse(
            lead_id=lead_id,
            score=saved_score,
            scored_at=saved_score.created_at,
        )

    def analyze(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
    ) -> QualificationAnalysisResponse:
        require_permission(current_user.role, "qualify_leads")
        lead = self._get_authorized_lead(current_user, lead_id)
        if not self.gemini_service.is_configured:
            raise ExternalServiceError("Gemini analysis is not configured")

        score_result = self._calculate_score(lead)
        analysis_id = uuid4()
        stale_after_seconds = max(
            60,
            (self.settings.gemini_timeout_ms * 2 // 1000) + 30,
        )
        self.qualification_repository.fail_stale_processing(
            current_user.organization_id,
            lead_id,
            created_before=(
                datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)
            ).isoformat(),
        )
        try:
            self.qualification_repository.create_analysis({
                "id": str(analysis_id),
                "organization_id": str(current_user.organization_id),
                "lead_id": str(lead_id),
                "provider": "gemini",
                "model": self.settings.gemini_model,
                "analysis_status": "processing",
                "raw_result": {},
            })
        except DatabaseOperationError as exc:
            if self._is_unique_violation(exc):
                raise ConflictError(
                    "A lead analysis is already in progress"
                ) from exc
            raise

        try:
            saved_score = self._save_score(
                current_user.organization_id,
                lead_id,
                score_result,
            )
            ai_result = self.gemini_service.analyze(lead, score_result)
        except (DatabaseOperationError, ExternalServiceError, ResourceNotFoundError) as exc:
            self._mark_analysis_failed(
                current_user.organization_id,
                lead_id,
                analysis_id,
                self._error_code(exc),
                exc,
            )
            raise

        completed_row = self.qualification_repository.update_analysis(
            current_user.organization_id,
            lead_id,
            analysis_id,
            self._analysis_values(ai_result, score_result),
        )
        if completed_row is None:
            raise DatabaseOperationError("Lead analysis could not be completed")

        self.lead_repository.record_activity(
            current_user.organization_id,
            lead_id,
            current_user.id,
            "lead_analyzed",
            "Lead qualification analysis completed",
            {
                "analysis_id": str(analysis_id),
                "score_id": str(saved_score.id),
                "total_score": saved_score.total_score,
            },
        )
        return QualificationAnalysisResponse(
            analysis=LeadAnalysis.model_validate(completed_row),
            score=saved_score,
        )

    def history(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
    ) -> QualificationHistoryResponse:
        if current_user.role in {"sales_agent", "sales_rep"}:
            require_permission(current_user.role, "view_assigned_leads")
        else:
            require_permission(current_user.role, "view_all_leads")
        self._get_authorized_lead(current_user, lead_id)
        scores, analyses = self.qualification_repository.get_history(
            current_user.organization_id,
            lead_id,
        )
        return QualificationHistoryResponse(
            lead_id=lead_id,
            scores=[LeadScore.model_validate(row) for row in scores],
            analyses=[LeadAnalysis.model_validate(row) for row in analyses],
        )

    def _get_authorized_lead(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
    ) -> dict:
        lead = self.lead_repository.get_by_id(
            current_user.organization_id,
            lead_id,
        )
        if not lead:
            raise ResourceNotFoundError("Lead not found")
        self.lead_service_authorize_read(current_user, lead)
        return lead

    def lead_service_authorize_read(
        self,
        current_user: AuthenticatedUser,
        lead: dict,
    ) -> None:
        if current_user.organization_id != UUID(str(lead["organization_id"])):
            raise ResourceNotFoundError("Lead not found")
        if current_user.role in {"sales_agent", "sales_rep"}:
            if str(lead.get("assigned_to")) != str(current_user.id):
                raise ResourceNotFoundError("Lead not found")

    def _calculate_score(self, lead: dict) -> ICPScoreResult:
        try:
            evidence = ICPEvidence.model_validate(lead.get("icp_evidence") or {})
        except PydanticValidationError as exc:
            raise ValidationError("Stored ICP evidence is invalid") from exc

        has_unknown_facts = any(
            getattr(evidence, field_name).value is None
            for field_name in type(evidence).model_fields
        )
        has_extractable_text = any(
            isinstance(lead.get(field_name), str) and lead[field_name].strip()
            for field_name in ("requirements", "service_required", "industry")
        )
        if (
            has_unknown_facts
            and has_extractable_text
            and self.gemini_service.is_configured
        ):
            extracted = self.gemini_service.extract_icp_evidence(lead)
            evidence = self._merge_evidence(evidence, extracted)
        return score_icp(evidence, self.settings)

    @staticmethod
    def _merge_evidence(
        explicit: ICPEvidence,
        extracted: ICPEvidence,
    ) -> ICPEvidence:
        merged: dict[str, dict] = {}
        for field_name in type(explicit).model_fields:
            explicit_fact = getattr(explicit, field_name)
            extracted_fact = getattr(extracted, field_name)
            if explicit_fact.value is not None or (
                extracted_fact.value is None and explicit_fact.evidence
            ):
                selected = explicit_fact
            else:
                selected = extracted_fact
            merged[field_name] = selected.model_dump(mode="json")
        return ICPEvidence.model_validate(merged)

    def _save_score(
        self,
        organization_id: UUID,
        lead_id: UUID,
        score_result: ICPScoreResult,
    ) -> LeadScore:
        values = score_result.model_dump(mode="json")
        fit_classification = values.pop("fit_classification")
        criteria_breakdown = values.pop("criteria_breakdown")
        values.update({
            "organization_id": str(organization_id),
            "lead_id": str(lead_id),
            "criteria_breakdown": {
                **criteria_breakdown,
                "_score_metadata": {
                    "fit_classification": fit_classification,
                },
            },
        })
        row = self.qualification_repository.get_latest_score(
            organization_id,
            lead_id,
        )
        if not self._score_matches(row, organization_id, lead_id, values):
            row = self.qualification_repository.create_score(values)
        updated_lead = self.lead_repository.update_score_fields(
            organization_id,
            lead_id,
            lead_score=score_result.total_score,
            priority=score_result.priority,
        )
        if not updated_lead:
            raise ResourceNotFoundError("Lead not found")
        return LeadScore.model_validate(row)

    @staticmethod
    def _score_matches(
        existing: dict | None,
        organization_id: UUID,
        lead_id: UUID,
        values: dict,
    ) -> bool:
        if (
            existing is None
            or str(existing.get("organization_id")) != str(organization_id)
            or str(existing.get("lead_id")) != str(lead_id)
        ):
            return False
        return all(
            existing.get(field_name) == values.get(field_name)
            for field_name in (
                "total_score",
                "priority",
                "criteria_breakdown",
                "scoring_version",
                "is_complete",
            )
        )

    def _analysis_values(
        self,
        result: GeminiAnalysisOutput,
        score: ICPScoreResult,
    ) -> dict:
        output = result.model_dump(mode="json")
        return {
            "analysis_status": "completed",
            "qualification": output["qualification"],
            "buying_intent": output["buying_intent"],
            "recommended_priority": output["recommended_priority"],
            "summary": output["summary"],
            "extracted_requirements": {
                "items": output["extracted_requirements"],
            },
            "intent_indicators": {
                "buying_intent": output["buying_intent"],
            },
            "identified_problems": output["identified_problems"],
            "workflow_gaps": output["workflow_gaps"],
            "missing_information": output["missing_information"],
            "suggested_next_action": output["suggested_next_action"],
            "confidence": output["confidence"],
            "icp_score_snapshot": score.model_dump(mode="json"),
            "raw_result": output,
            "error_code": None,
        }

    def _mark_analysis_failed(
        self,
        organization_id: UUID,
        lead_id: UUID,
        analysis_id: UUID,
        error_code: str,
        original_error: Exception,
    ) -> None:
        try:
            row = self.qualification_repository.update_analysis(
                organization_id,
                lead_id,
                analysis_id,
                {
                    "analysis_status": "failed",
                    "error_code": error_code,
                },
            )
            if row is None:
                raise DatabaseOperationError(
                    "Failed analysis status could not be persisted"
                )
        except DatabaseOperationError as persistence_error:
            raise persistence_error from original_error

    @staticmethod
    def _is_unique_violation(exc: DatabaseOperationError) -> bool:
        current: BaseException | None = exc
        while current is not None:
            if getattr(current, "code", None) == "23505":
                return True
            current = current.__cause__ or current.__context__
        return False

    @staticmethod
    def _error_code(exc: Exception) -> str:
        if isinstance(exc, AIProviderRateLimitError):
            return "provider_rate_limited"
        if isinstance(exc, AIProviderTimeoutError):
            return "provider_timeout"
        if isinstance(exc, ResourceNotFoundError):
            return "lead_unavailable"
        if isinstance(exc, DatabaseOperationError):
            return "database_error"
        return "provider_error"
