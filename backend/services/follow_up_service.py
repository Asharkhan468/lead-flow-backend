"""AI follow-up and human approval business logic."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from backend.auth.permissions import require_permission
from backend.config.settings import Settings
from backend.database.repositories.follow_up_repository import FollowUpRepository
from backend.database.repositories.lead_repository import LeadRepository
from backend.models.auth import AuthenticatedUser
from backend.models.email_draft import EmailDraftStatus
from backend.schemas.follow_up import (
    FollowUpApproveRequest,
    FollowUpEditRequest,
    FollowUpGenerateRequest,
    FollowUpGenerateResponse,
    FollowUpListResponse,
    FollowUpRejectRequest,
    FollowUpScheduleRequest,
    FollowUpSendResponse,
    FollowUpStatsResponse,
    GeminiEmailDraftOutput,
)
from backend.services.gemini_analysis_service import GeminiAnalysisService
from backend.utils.exceptions import (
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AuthorizationError,
    ConflictError,
    DatabaseOperationError,
    ExternalServiceError,
    ResourceNotFoundError,
    ValidationError,
)


class FollowUpService:
    def __init__(
        self,
        lead_repository: LeadRepository,
        follow_up_repository: FollowUpRepository,
        gemini_service: GeminiAnalysisService,
        settings: Settings,
    ) -> None:
        self.lead_repository = lead_repository
        self.follow_up_repository = follow_up_repository
        self.gemini_service = gemini_service
        self.settings = settings

    # ------------------------------------------------------------------
    # Draft generation
    # ------------------------------------------------------------------

    def generate_draft(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
        request: FollowUpGenerateRequest,
    ) -> FollowUpGenerateResponse:
        require_permission(current_user.role, "manage_follow_ups")

        lead = self._get_authorized_lead(current_user, lead_id)

        existing_drafts, _ = self.follow_up_repository.list_drafts(
            current_user.organization_id,
            lead_id=lead_id,
            status="draft",
            page=1,
            page_size=1,
        )
        if existing_drafts:
            raise ConflictError(
                "A draft already exists for this lead. Edit or approve it instead."
            )

        qualification = self._get_latest_qualification(
            current_user.organization_id, lead_id
        )
        score = self._get_latest_score(current_user.organization_id, lead_id)

        simulated = not self.gemini_service.is_configured

        if simulated:
            draft_values = self._build_simulated_draft(lead, qualification, score)
        else:
            try:
                gemini_output = self._generate_with_gemini(
                    lead, qualification, score, request
                )
                draft_values = {
                    "recipient": str(lead.get("email", "")),
                    "subject": gemini_output.subject,
                    "body": gemini_output.body,
                    "tone": request.tone,
                    "status": EmailDraftStatus.DRAFT,
                    "next_follow_up_date": self._compute_next_follow_up(
                        gemini_output.recommended_next_follow_up_days
                    ),
                }
            except (
                AIProviderRateLimitError,
                AIProviderTimeoutError,
                ExternalServiceError,
            ):
                raise

        draft_values.update({
            "organization_id": str(current_user.organization_id),
            "lead_id": str(lead_id),
            "created_by": current_user.id,
        })

        row = self.follow_up_repository.create_draft(draft_values)

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=lead_id,
            actor_id=current_user.id,
            event_type="follow_up_draft_generated",
            description="AI follow-up draft generated",
            details={
                "draft_id": str(row["id"]),
                "recipient": draft_values.get("recipient"),
                "subject": draft_values.get("subject"),
                "simulated": simulated,
            },
        )

        return FollowUpGenerateResponse(
            draft=self._row_to_email_draft(row),
            simulated=simulated,
        )

    # ------------------------------------------------------------------
    # Draft listing / retrieval
    # ------------------------------------------------------------------

    def list_drafts(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> FollowUpListResponse:
        require_permission(current_user.role, "manage_follow_ups")

        drafts, total = self.follow_up_repository.list_drafts(
            current_user.organization_id,
            lead_id=lead_id,
            status=status,
            page=page,
            page_size=page_size,
        )
        return FollowUpListResponse(
            drafts=[self._row_to_email_draft(row) for row in drafts],
            total=total,
        )

    def get_draft(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
    ) -> Any:
        require_permission(current_user.role, "manage_follow_ups")

        row = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")
        return self._row_to_email_draft(row)

    # ------------------------------------------------------------------
    # Draft editing
    # ------------------------------------------------------------------

    def edit_draft(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
        request: FollowUpEditRequest,
    ) -> Any:
        require_permission(current_user.role, "manage_follow_ups")

        existing = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not existing:
            raise ResourceNotFoundError("Follow-up draft not found")

        existing_status = existing.get("status")
        if existing_status in {"sent", "simulated", "rejected", "failed"}:
            raise ValidationError(
                f"Cannot edit a draft in {existing_status} status"
            )

        values: dict[str, Any] = {}
        if request.subject is not None:
            values["subject"] = request.subject
        if request.body is not None:
            values["body"] = request.body
        if request.tone is not None:
            values["tone"] = request.tone
        if request.recipient is not None:
            values["recipient"] = str(request.recipient)

        if not values:
            raise ValidationError("No fields to update")

        row = self.follow_up_repository.update_draft(
            current_user.organization_id, draft_id, values
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=UUID(str(existing["lead_id"])),
            actor_id=current_user.id,
            event_type="follow_up_draft_edited",
            description="Follow-up draft edited",
            details={
                "draft_id": str(draft_id),
                "updated_fields": list(values.keys()),
            },
        )

        return self._row_to_email_draft(row)

    # ------------------------------------------------------------------
    # Approval and rejection
    # ------------------------------------------------------------------

    def approve_draft(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
        _request: FollowUpApproveRequest,
    ) -> Any:
        require_permission(current_user.role, "manage_follow_ups")

        existing = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not existing:
            raise ResourceNotFoundError("Follow-up draft not found")

        if existing.get("status") != "draft":
            raise ValidationError(
                f"Only drafts in 'draft' status can be approved, found: {existing.get('status')}"
            )

        if not existing.get("recipient") or not existing.get("subject") or not existing.get("body"):
            raise ValidationError(
                "Draft must have a recipient, subject, and body before approval"
            )

        row = self.follow_up_repository.approve_draft(
            current_user.organization_id, draft_id, current_user.id
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=UUID(str(existing["lead_id"])),
            actor_id=current_user.id,
            event_type="follow_up_draft_approved",
            description="Follow-up draft approved",
            details={"draft_id": str(draft_id)},
        )

        return self._row_to_email_draft(row)

    def reject_draft(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
        request: FollowUpRejectRequest,
    ) -> Any:
        require_permission(current_user.role, "manage_follow_ups")

        existing = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not existing:
            raise ResourceNotFoundError("Follow-up draft not found")

        if existing.get("status") not in {"draft", "pending_review"}:
            raise ValidationError(
                f"Cannot reject a draft in {existing.get('status')} status"
            )

        row = self.follow_up_repository.reject_draft(
            current_user.organization_id, draft_id, request.reason
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=UUID(str(existing["lead_id"])),
            actor_id=current_user.id,
            event_type="follow_up_draft_rejected",
            description="Follow-up draft rejected",
            details={
                "draft_id": str(draft_id),
                "reason": request.reason,
            },
        )

        return self._row_to_email_draft(row)

    # ------------------------------------------------------------------
    # Email sending
    # ------------------------------------------------------------------

    def send_draft(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
        request: FollowUpSendRequest,
    ) -> FollowUpSendResponse:
        require_permission(current_user.role, "manage_follow_ups")

        existing = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not existing:
            raise ResourceNotFoundError("Follow-up draft not found")

        if existing.get("status") != "approved":
            raise ValidationError(
                f"Only approved drafts can be sent, found: {existing.get('status')}"
            )

        if not existing.get("recipient") or not existing.get("subject") or not existing.get("body"):
            raise ValidationError(
                "Draft must have a recipient, subject, and body before sending"
            )

        simulated = request.simulated or not self._email_provider_configured()

        if simulated:
            row = self.follow_up_repository.mark_sent(
                current_user.organization_id, draft_id, simulated=True
            )
            if not row:
                raise ResourceNotFoundError("Follow-up draft not found")

            self.lead_repository.record_activity(
                organization_id=current_user.organization_id,
                lead_id=UUID(str(existing["lead_id"])),
                actor_id=current_user.id,
                event_type="follow_up_simulated_send",
                description="Simulated email send completed",
                details={
                    "draft_id": str(draft_id),
                    "recipient": existing.get("recipient"),
                    "simulated": True,
                },
            )

            return FollowUpSendResponse(
                draft_id=draft_id,
                status=EmailDraftStatus.SIMULATED,
                sent_at=None,
                provider_message_id=None,
                simulated=True,
                error=None,
            )

        # Real provider path
        try:
            provider_message_id = self._send_via_provider(
                recipient=str(existing["recipient"]),
                subject=str(existing["subject"]),
                body=str(existing["body"]),
            )
        except ExternalServiceError as exc:
            self.follow_up_repository.mark_failed(
                current_user.organization_id, draft_id, str(exc)
            )
            self.lead_repository.record_activity(
                organization_id=current_user.organization_id,
                lead_id=UUID(str(existing["lead_id"])),
                actor_id=current_user.id,
                event_type="follow_up_send_failed",
                description="Email send failed",
                details={
                    "draft_id": str(draft_id),
                    "error": str(exc),
                },
            )
            return FollowUpSendResponse(
                draft_id=draft_id,
                status=EmailDraftStatus.FAILED,
                sent_at=None,
                provider_message_id=None,
                simulated=False,
                error=str(exc),
            )

        row = self.follow_up_repository.mark_sent(
            current_user.organization_id, draft_id, provider_message_id=provider_message_id
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=UUID(str(existing["lead_id"])),
            actor_id=current_user.id,
            event_type="follow_up_email_sent",
            description="Follow-up email sent",
            details={
                "draft_id": str(draft_id),
                "recipient": existing.get("recipient"),
                "provider_message_id": provider_message_id,
            },
        )

        return FollowUpSendResponse(
            draft_id=draft_id,
            status=EmailDraftStatus.SENT,
            sent_at=None,
            provider_message_id=provider_message_id,
            simulated=False,
            error=None,
        )

    # ------------------------------------------------------------------
    # Follow-up scheduling
    # ------------------------------------------------------------------

    def update_schedule(
        self,
        current_user: AuthenticatedUser,
        draft_id: UUID,
        request: FollowUpScheduleRequest,
    ) -> Any:
        require_permission(current_user.role, "manage_follow_ups")

        existing = self.follow_up_repository.get_draft(
            current_user.organization_id, draft_id
        )
        if not existing:
            raise ResourceNotFoundError("Follow-up draft not found")

        if request.next_follow_up_date <= datetime.now(timezone.utc):
            raise ValidationError(
                "Next follow-up date must be in the future"
            )

        row = self.follow_up_repository.update_schedule(
            current_user.organization_id,
            draft_id,
            request.next_follow_up_date.isoformat(),
        )
        if not row:
            raise ResourceNotFoundError("Follow-up draft not found")

        self.lead_repository.record_activity(
            organization_id=current_user.organization_id,
            lead_id=UUID(str(existing["lead_id"])),
            actor_id=current_user.id,
            event_type="follow_up_schedule_updated",
            description="Next follow-up date updated",
            details={
                "draft_id": str(draft_id),
                "next_follow_up_date": request.next_follow_up_date.isoformat(),
            },
        )

        return self._row_to_email_draft(row)

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def get_stats(
        self,
        current_user: AuthenticatedUser,
    ) -> FollowUpStatsResponse:
        require_permission(current_user.role, "manage_follow_ups")

        stats = self.follow_up_repository.get_stats(
            current_user.organization_id
        )
        return FollowUpStatsResponse(**stats)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _get_authorized_lead(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
    ) -> dict[str, Any]:
        lead = self.lead_repository.get_by_id(
            current_user.organization_id, lead_id
        )
        if not lead:
            raise ResourceNotFoundError("Lead not found")
        if current_user.organization_id != UUID(str(lead["organization_id"])):
            raise ResourceNotFoundError("Lead not found")
        return lead

    def _get_latest_qualification(
        self,
        organization_id: UUID,
        lead_id: UUID,
    ) -> dict[str, Any] | None:
        try:
            scores, _ = self.follow_up_repository.client.table("lead_scores").select("*").eq(
                "organization_id", str(organization_id)
            ).eq("lead_id", str(lead_id)).order("created_at", desc=True).limit(1).execute()
            # This is a placeholder; qualification data comes from lead_analyses
            return None
        except Exception:
            return None

    def _get_latest_score(
        self,
        organization_id: UUID,
        lead_id: UUID,
    ) -> Any | None:
        return None

    def _build_simulated_draft(
        self,
        lead: dict[str, Any],
        qualification: dict[str, Any] | None,
        score: Any | None,
    ) -> dict[str, Any]:
        full_name = lead.get("full_name", "Valued Prospect")
        company = lead.get("company_name") or "your company"
        service = lead.get("service_required") or "our services"
        industry = lead.get("industry") or "your industry"

        subject = f"Following up on {service} for {company}"
        body = (
            f"Hi {full_name},\n\n"
            f"Thank you for your interest in {service}. Based on what you shared "
            f"about {company} and your work in {industry}, I'd love to discuss how "
            f"we can help you achieve your goals.\n\n"
            f"Are you available for a brief call next week to explore this further?\n\n"
            f"Best regards,\nYour Sales Team"
        )

        return {
            "recipient": str(lead.get("email", "")),
            "subject": subject,
            "body": body,
            "tone": "professional",
            "status": EmailDraftStatus.DRAFT,
            "next_follow_up_date": (
                datetime.now(timezone.utc) + timedelta(days=3)
            ).isoformat(),
        }

    def _generate_with_gemini(
        self,
        lead: dict[str, Any],
        qualification: dict[str, Any] | None,
        score: Any | None,
        request: FollowUpGenerateRequest,
    ) -> GeminiEmailDraftOutput:
        prompt = self._build_gemini_prompt(lead, qualification, score, request)

        text = self.gemini_service._generate_text(
            prompt,
            GeminiEmailDraftOutput,
            temperature=0.3,
        )

        try:
            return GeminiEmailDraftOutput.model_validate_json(text)
        except Exception as exc:
            raise ExternalServiceError(
                "Gemini returned invalid email draft output"
            ) from exc

    def _build_gemini_prompt(
        self,
        lead: dict[str, Any],
        qualification: dict[str, Any] | None,
        score: Any | None,
        request: FollowUpGenerateRequest,
    ) -> str:
        full_name = lead.get("full_name", "there")
        company = lead.get("company_name") or "your company"
        service = lead.get("service_required") or "our services"
        industry = lead.get("industry") or "your industry"
        requirements = lead.get("requirements") or "No specific requirements provided."
        urgency = lead.get("urgency") or "No specific urgency indicated."
        budget = lead.get("monthly_budget")
        budget_str = f"${budget}" if budget is not None else "Not specified"
        website = lead.get("website") or "No website provided"

        score_context = ""
        if score is not None:
            score_data = score.model_dump(mode="json") if hasattr(score, "model_dump") else {}
            score_context = (
                f"\nICP Score: {score_data.get('total_score', 'N/A')}/100 "
                f"({score_data.get('fit_classification', 'unknown')} fit, "
                f"{score_data.get('priority', 'unknown')} priority)"
            )

        qual_context = ""
        if qualification is not None:
            qual_context = (
                f"\nQualification: {qualification.get('qualification', 'unknown')} "
                f"(buying intent: {qualification.get('buying_intent', 'unknown')})"
            )

        return (
            "Write a concise, professional, personalized email draft for a sales "
            "follow-up. Use only the information provided below. Do not invent "
            "company facts, achievements, or customer references. Do not promise "
            "guaranteed results. Do not mention ICP scores or internal system data. "
            "Keep the tone helpful and natural.\n\n"
            f"Recipient: {full_name}\n"
            f"Company: {company}\n"
            f"Industry: {industry}\n"
            f"Service interest: {service}\n"
            f"Website: {website}\n"
            f"Requirements: {requirements}\n"
            f"Urgency: {urgency}\n"
            f"Monthly budget: {budget_str}\n"
            f"Email purpose: {request.purpose}\n"
            f"{score_context}\n"
            f"{qual_context}\n\n"
            "Return a JSON object with: subject, body, purpose, "
            "recommended_next_follow_up_days (1-90), confidence (0-1)."
        )

    def _compute_next_follow_up(self, days: int | None) -> str:
        if days is None:
            days = 3
        return (
            datetime.now(timezone.utc) + timedelta(days=max(1, min(days, 90)))
        ).isoformat()

    def _email_provider_configured(self) -> bool:
        return bool(
            getattr(self.settings, "smtp_host", None)
            or getattr(self.settings, "sendgrid_api_key", None)
            or getattr(self.settings, "resend_api_key", None)
        )

    def _send_via_provider(
        self,
        recipient: str,
        subject: str,
        body: str,
    ) -> str:
        smtp_host = getattr(self.settings, "smtp_host", None)
        sendgrid_key = getattr(self.settings, "sendgrid_api_key", None)
        resend_key = getattr(self.settings, "resend_api_key", None)

        if not smtp_host and not sendgrid_key and not resend_key:
            raise ExternalServiceError(
                "No email provider is configured"
            )

        raise ExternalServiceError(
            "Email provider send is not implemented in this module"
        )

    @staticmethod
    def _row_to_email_draft(row: dict[str, Any]) -> Any:
        from backend.models.email_draft import EmailDraft

        return EmailDraft.model_validate(row)
