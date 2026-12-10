"""Tests for Module 6: AI Follow-up & Human Approval."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from pydantic import ValidationError as PydanticValidationError

from backend.api.follow_up_routes import get_follow_up_service
from backend.auth.dependencies import get_current_user
from backend.database.repositories.follow_up_repository import FollowUpRepository
from backend.database.repositories.lead_repository import LeadRepository
from backend.main import create_app
from backend.models.auth import AuthenticatedUser
from backend.models.email_draft import EmailDraft, EmailDraftStatus
from backend.schemas.follow_up import (
    FollowUpApproveRequest,
    FollowUpEditRequest,
    FollowUpGenerateRequest,
    FollowUpRejectRequest,
    FollowUpScheduleRequest,
    FollowUpSendRequest,
    FollowUpStatsResponse,
)
from backend.services.follow_up_service import FollowUpService
from backend.services.gemini_analysis_service import (
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    ExternalServiceError,
    GeminiAnalysisService,
)
from backend.utils.exceptions import (
    AuthorizationError,
    ConflictError,
    DatabaseOperationError,
    ResourceNotFoundError,
    ValidationError,
)

ORG_ID = UUID("10000000-0000-0000-0000-000000000001")
LEAD_ID = UUID("30000000-0000-0000-0000-000000000001")
USER_ID = UUID("50000000-0000-0000-0000-000000000003")
OTHER_ORG_ID = UUID("60000000-0000-0000-0000-000000000004")


def make_user(role: str = "sales_agent", *, user_id: UUID | None = None, org_id: UUID | None = None) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id or USER_ID,
        email="user@example.com",
        organization_id=org_id or ORG_ID,
        role=role,
        is_active=True,
    )


def make_lead(*, org_id: UUID | None = None, lead_id: UUID | None = None) -> dict:
    return {
        "id": str(lead_id or LEAD_ID),
        "organization_id": str(org_id or ORG_ID),
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "company_name": "Acme Marketing",
        "industry": "Digital Marketing",
        "service_required": "PPC management",
        "monthly_budget": "5000",
        "currency": "USD",
        "requirements": "Need help with Google Ads campaigns",
        "urgency": "medium",
        "lead_source": "website",
        "qualification_status": "qualified",
        "lead_score": 85,
        "priority": "high",
        "status": "new",
        "assigned_to": str(USER_ID),
        "contact_consent": False,
        "icp_evidence": {},
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }


class Query:
    def __init__(self, data: list[dict] | None = None) -> None:
        self._data = list(data or [])
        self.payload: dict | None = None
        self.update_payload: dict | None = None
        self.filters: list[tuple[str, object]] = []
        self.actions: list[str] = []
        self.order_by: str | None = None
        self.descending: bool = False
        self.start: int | None = None
        self.end: int | None = None
        self.count: int | None = None

    def insert(self, payload, **_kwargs) -> "Query":
        self.payload = payload
        self.actions.append("insert")
        row = dict(payload)
        if "id" not in row:
            row["id"] = str(uuid4())
        if "created_at" not in row:
            row["created_at"] = "2026-01-01T00:00:00Z"
        if "updated_at" not in row:
            row["updated_at"] = "2026-01-01T00:00:00Z"
        self._data.append(row)
        return self

    def update(self, payload) -> "Query":
        self.update_payload = dict(payload)
        self.actions.append("update")
        return self

    def select(self, columns="*", count=None) -> "Query":
        self.actions.append("select")
        return self

    def eq(self, column, value) -> "Query":
        self.filters.append((column, value))
        return self

    def in_(self, column, values) -> "Query":
        self.filters.append((f"in_({column})", values))
        return self

    def order(self, column, desc=False) -> "Query":
        self.order_by = column
        self.descending = desc
        return self

    def range(self, start, end) -> "Query":
        self.start = start
        self.end = end
        return self

    def limit(self, value: int) -> "Query":
        self.actions.append(("limit", value))
        return self

    def execute(self) -> SimpleNamespace:
        # Find matching rows first (Supabase WHERE applies before UPDATE)
        results = self._data
        for column, value in self.filters:
            if column.startswith("in_("):
                col = column[4:-1]
                results = [r for r in results if str(r.get(col)) in [str(v) for v in value]]
            else:
                results = [r for r in results if str(r.get(column)) == str(value)]

        # Apply update to matching rows
        if self.update_payload is not None:
            for row in results:
                row.update(self.update_payload)

        # Ordering
        if self.order_by:
            reverse = self.descending
            results.sort(key=lambda r: str(r.get(self.order_by, "")), reverse=reverse)

        # Pagination
        if self.start is not None and self.end is not None:
            results = results[self.start : self.end + 1]
        elif self.start is not None:
            results = results[self.start :]

        limit_actions = [a for a in self.actions if isinstance(a, tuple) and a[0] == "limit"]
        if limit_actions:
            limit_value = limit_actions[-1][1]
            results = results[:limit_value]

        count = self.count if self.count is not None else len(results)
        return SimpleNamespace(data=results, count=count)


class Client:
    def __init__(self) -> None:
        self.queries: dict[str, Query] = {}
        self.rpc_calls: list[tuple[str, dict]] = []
        self.postgrest = SimpleNamespace(auth=lambda _token: None)

    def table(self, table_name: str) -> Query:
        if table_name not in self.queries:
            self.queries[table_name] = Query()
        return self.queries[table_name]

    def rpc(self, function_name: str, params: dict):
        self.rpc_calls.append((function_name, params))
        return Query()


def _seed(client: Client, table: str, data: list[dict]) -> None:
    client.queries[table] = Query(data)


def make_service(
    *,
    lead: dict | None = None,
    drafts: list[dict] | None = None,
    gemini_configured: bool = False,
    gemini_output: dict | None = None,
    gemini_error: Exception | None = None,
) -> tuple[FollowUpService, Client]:
    authenticated_client = Client()
    trusted_client = Client()

    if lead:
        _seed(authenticated_client, "leads", [lead])
        _seed(trusted_client, "leads", [lead])
    if drafts:
        _seed(authenticated_client, "email_drafts", drafts)
        _seed(trusted_client, "email_drafts", drafts)

    lead_repo = LeadRepository(authenticated_client, "", trusted_client=trusted_client)
    follow_up_repo = FollowUpRepository(authenticated_client, trusted_client=trusted_client)

    gemini_service = GeminiAnalysisService(
        SimpleNamespace(
            gemini_api_key="test-key" if gemini_configured else None,
            gemini_model="gemini-3.5-flash-lite",
            gemini_fallback_model=None,
            gemini_timeout_ms=30000,
            qualification_icp_profile="test profile",
        ),
        client=SimpleNamespace() if gemini_configured else None,
    )

    if gemini_error is not None:
        gemini_service._generate_text = lambda *args, **kwargs: (_ for _ in ()).throw(gemini_error)  # type: ignore[method-assign]
    elif gemini_output is not None:
        gemini_service._generate_text = lambda *args, **kwargs: __import__("json").dumps(gemini_output)  # type: ignore[method-assign]

    service = FollowUpService(lead_repo, follow_up_repo, gemini_service, SimpleNamespace())
    return service, trusted_client


# ------------------------------------------------------------------
# Draft generation tests
# ------------------------------------------------------------------

def test_generate_draft_success_with_gemini():
    lead = make_lead()
    gemini_output = {
        "subject": "Following up on PPC management for Acme Marketing",
        "body": "Hi Jane Doe,\n\nThank you for your interest...\n\nBest regards,\nSales Team",
        "purpose": "introduction",
        "recommended_next_follow_up_days": 3,
        "confidence": 0.9,
    }
    service, trusted_client = make_service(
        lead=lead,
        gemini_configured=True,
        gemini_output=gemini_output,
    )
    user = make_user(role="sales_agent")

    result = service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())

    assert result.draft.subject == gemini_output["subject"]
    assert result.draft.body == gemini_output["body"]
    assert result.draft.recipient == "jane@example.com"
    assert result.draft.status == EmailDraftStatus.DRAFT
    assert result.simulated is False
    assert trusted_client.queries["email_drafts"].actions == ["insert", "select"]
    assert trusted_client.queries["activities"].actions == ["insert"]


def test_generate_draft_simulated_when_gemini_not_configured():
    lead = make_lead()
    service, trusted_client = make_service(
        lead=lead,
        gemini_configured=False,
    )
    user = make_user(role="sales_agent")

    result = service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())

    assert result.draft.subject is not None
    assert result.draft.body is not None
    assert result.draft.status == EmailDraftStatus.DRAFT
    assert result.simulated is True


def test_generate_draft_duplicate_prevention():
    lead = make_lead()
    existing_draft = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Existing draft",
        "body": "Existing body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(lead=lead, drafts=[existing_draft])
    user = make_user(role="sales_agent")

    with pytest.raises(ConflictError):
        service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())


def test_generate_draft_invalid_lead():
    service, _ = make_service()
    user = make_user(role="sales_agent")

    with pytest.raises(ResourceNotFoundError):
        service.generate_draft(user, uuid4(), FollowUpGenerateRequest())


def test_generate_draft_cross_organization():
    lead = make_lead(org_id=OTHER_ORG_ID)
    service, _ = make_service(lead=lead)
    user = make_user(role="sales_agent")

    with pytest.raises(ResourceNotFoundError):
        service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())


def test_generate_draft_gemini_error():
    lead = make_lead()
    service, _ = make_service(
        lead=lead,
        gemini_configured=True,
        gemini_error=ExternalServiceError("Gemini failed"),
    )
    user = make_user(role="sales_agent")

    with pytest.raises(ExternalServiceError):
        service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())


def test_generate_draft_gemini_rate_limit():
    lead = make_lead()
    service, _ = make_service(
        lead=lead,
        gemini_configured=True,
        gemini_error=AIProviderRateLimitError("Rate limited"),
    )
    user = make_user(role="sales_agent")

    with pytest.raises(AIProviderRateLimitError):
        service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())


def test_generate_draft_gemini_timeout():
    lead = make_lead()
    service, _ = make_service(
        lead=lead,
        gemini_configured=True,
        gemini_error=AIProviderTimeoutError("Timeout"),
    )
    user = make_user(role="sales_agent")

    with pytest.raises(AIProviderTimeoutError):
        service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())


# ------------------------------------------------------------------
# Draft editing tests
# ------------------------------------------------------------------

def test_edit_draft_valid():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Old subject",
        "body": "Old body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, trusted_client = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    result = service.edit_draft(
        user, draft_id,
        FollowUpEditRequest(subject="New subject", body="New body"),
    )

    assert result.subject == "New subject"
    assert result.body == "New body"
    assert trusted_client.queries["email_drafts"].update_payload == {"subject": "New subject", "body": "New body"}
    assert trusted_client.queries["activities"].actions == ["insert"]


def test_edit_draft_invalid_email_raises_validation():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(PydanticValidationError):
        FollowUpEditRequest(recipient="not-an-email")


def test_edit_draft_empty_subject_raises_validation():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(PydanticValidationError):
        FollowUpEditRequest(subject="")


def test_edit_draft_sent_draft_rejected():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "sent",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.edit_draft(
            user, draft_id,
            FollowUpEditRequest(subject="New subject"),
        )


def test_edit_draft_cross_organization():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ResourceNotFoundError):
        service.edit_draft(
            user, draft_id,
            FollowUpEditRequest(subject="New subject"),
        )


# ------------------------------------------------------------------
# Approval and rejection tests
# ------------------------------------------------------------------

def test_approve_draft_valid():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, trusted_client = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    result = service.approve_draft(user, draft_id, FollowUpApproveRequest())

    assert result.status == EmailDraftStatus.APPROVED
    assert trusted_client.queries["activities"].actions == ["insert"]


def test_approve_draft_already_approved():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "approved",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.approve_draft(user, draft_id, FollowUpApproveRequest())


def test_approve_draft_missing_fields():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": None,
        "subject": None,
        "body": None,
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.approve_draft(user, draft_id, FollowUpApproveRequest())


def test_reject_draft_valid():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    result = service.reject_draft(
        user, draft_id, FollowUpRejectRequest(reason="Not relevant")
    )

    assert result.status == EmailDraftStatus.REJECTED


def test_reject_draft_sent_draft():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "sent",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.reject_draft(user, draft_id, FollowUpRejectRequest())


# ------------------------------------------------------------------
# Email sending tests
# ------------------------------------------------------------------

def test_send_draft_approved_simulated():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "approved",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, trusted_client = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    result = service.send_draft(user, draft_id, FollowUpSendRequest(simulated=True))

    assert result.status == EmailDraftStatus.SIMULATED
    assert result.simulated is True
    assert result.error is None
    assert trusted_client.queries["activities"].actions == ["insert"]


def test_send_draft_pending_rejected():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "pending_review",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.send_draft(user, draft_id, FollowUpSendRequest())


def test_send_draft_rejected_cannot_send():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "rejected",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.send_draft(user, draft_id, FollowUpSendRequest())


def test_send_draft_already_sent():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "sent",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ValidationError):
        service.send_draft(user, draft_id, FollowUpSendRequest(simulated=True))


# ------------------------------------------------------------------
# Follow-up scheduling tests
# ------------------------------------------------------------------

def test_update_schedule_valid():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))
    future_date = datetime.now(timezone.utc) + timedelta(days=7)

    result = service.update_schedule(
        user, draft_id, FollowUpScheduleRequest(next_follow_up_date=future_date)
    )

    assert result.next_follow_up_date is not None


def test_update_schedule_past_date_rejected():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))
    past_date = datetime.now(timezone.utc) - timedelta(days=1)

    with pytest.raises(ValidationError):
        service.update_schedule(
            user, draft_id, FollowUpScheduleRequest(next_follow_up_date=past_date)
        )


# ------------------------------------------------------------------
# Stats tests
# ------------------------------------------------------------------

def test_get_stats():
    drafts = [
        {"id": str(uuid4()), "organization_id": str(ORG_ID), "lead_id": str(LEAD_ID), "status": "draft"},
        {"id": str(uuid4()), "organization_id": str(ORG_ID), "lead_id": str(LEAD_ID), "status": "approved"},
        {"id": str(uuid4()), "organization_id": str(ORG_ID), "lead_id": str(LEAD_ID), "status": "sent"},
        {"id": str(uuid4()), "organization_id": str(ORG_ID), "lead_id": str(LEAD_ID), "status": "rejected"},
    ]
    service, _ = make_service(drafts=drafts)
    user = make_user(role="sales_agent")

    result = service.get_stats(user)

    assert result.total_drafts == 4
    assert result.pending_review == 0
    assert result.approved == 1
    assert result.sent == 1
    assert result.simulated == 0
    assert result.rejected == 1
    assert result.failed == 0


# ------------------------------------------------------------------
# Activity integration tests
# ------------------------------------------------------------------

def test_activity_recorded_on_generate():
    lead = make_lead()
    service, trusted_client = make_service(
        lead=lead,
        gemini_configured=False,
    )
    user = make_user(role="sales_agent")

    service.generate_draft(user, LEAD_ID, FollowUpGenerateRequest())

    activity_payload = trusted_client.queries["activities"].payload
    assert activity_payload is not None
    assert activity_payload["event_type"] == "follow_up_draft_generated"
    assert activity_payload["organization_id"] == str(ORG_ID)
    assert activity_payload["actor_id"] == str(USER_ID)
    assert activity_payload["lead_id"] == str(LEAD_ID)


def test_activity_recorded_on_approve():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, trusted_client = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    service.approve_draft(user, draft_id, FollowUpApproveRequest())

    activity_payload = trusted_client.queries["activities"].payload
    assert activity_payload is not None
    assert activity_payload["event_type"] == "follow_up_draft_approved"


def test_activity_recorded_on_send():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "approved",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, trusted_client = make_service(drafts=[existing])
    user = make_user(role="sales_agent")
    draft_id = UUID(str(existing["id"]))

    service.send_draft(user, draft_id, FollowUpSendRequest(simulated=True))

    activity_payload = trusted_client.queries["activities"].payload
    assert activity_payload is not None
    assert activity_payload["event_type"] == "follow_up_simulated_send"


# ------------------------------------------------------------------
# Cross-organization isolation tests
# ------------------------------------------------------------------

def test_get_draft_cross_organization():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")  # user belongs to ORG_ID, not OTHER_ORG_ID
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ResourceNotFoundError):
        service.get_draft(user, draft_id)


def test_list_drafts_organization_isolation():
    org_a_draft = {
        "id": str(uuid4()),
        "organization_id": str(ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Org A draft",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    org_b_draft = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "other@example.com",
        "subject": "Org B draft",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[org_a_draft, org_b_draft])
    user = make_user(role="sales_agent")  # belongs to ORG_ID

    result = service.list_drafts(user, lead_id=LEAD_ID)

    assert result.total == 1
    assert len(result.drafts) == 1
    assert result.drafts[0].subject == "Org A draft"
    assert result.drafts[0].organization_id == ORG_ID


def test_reject_draft_cross_organization():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")  # belongs to ORG_ID, not OTHER_ORG_ID
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ResourceNotFoundError):
        service.reject_draft(user, draft_id, FollowUpRejectRequest())


def test_send_draft_cross_organization():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "approved",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")  # belongs to ORG_ID, not OTHER_ORG_ID
    draft_id = UUID(str(existing["id"]))

    with pytest.raises(ResourceNotFoundError):
        service.send_draft(user, draft_id, FollowUpSendRequest(simulated=True))


def test_update_schedule_cross_organization():
    existing = {
        "id": str(uuid4()),
        "organization_id": str(OTHER_ORG_ID),
        "lead_id": str(LEAD_ID),
        "recipient": "jane@example.com",
        "subject": "Subject",
        "body": "Body",
        "status": "draft",
        "created_by": str(USER_ID),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    service, _ = make_service(drafts=[existing])
    user = make_user(role="sales_agent")  # belongs to ORG_ID, not OTHER_ORG_ID
    draft_id = UUID(str(existing["id"]))
    future_date = datetime.now(timezone.utc) + timedelta(days=7)

    with pytest.raises(ResourceNotFoundError):
        service.update_schedule(
            user, draft_id, FollowUpScheduleRequest(next_follow_up_date=future_date)
        )


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------

def test_follow_up_routes_registered():
    app = create_app()
    paths = app.openapi()["paths"]
    assert "/api/v1/leads/{lead_id}/follow-ups/generate" in paths
    assert "/api/v1/leads/follow-ups/{draft_id}" in paths
    assert "/api/v1/leads/follow-ups/{draft_id}/approve" in paths
    assert "/api/v1/leads/follow-ups/{draft_id}/reject" in paths
    assert "/api/v1/leads/follow-ups/{draft_id}/send" in paths
    assert "/api/v1/leads/follow-ups/{draft_id}/schedule" in paths


def test_follow_up_stats_route_is_not_parsed_as_a_draft_id():
    app = create_app()
    from fastapi.testclient import TestClient

    response = TestClient(app).get("/api/v1/leads/follow-ups/stats")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_generate_route_integration():
    app = create_app()
    user = make_user(role="sales_agent")
    lead = make_lead()

    class MockService:
        def generate_draft(self, current_user, lead_id, request):
            from backend.models.email_draft import EmailDraft
            return SimpleNamespace(
                draft=EmailDraft(
                    id=uuid4(),
                    organization_id=ORG_ID,
                    lead_id=lead_id,
                    recipient="jane@example.com",
                    subject="Test Subject",
                    body="Test Body",
                    status=EmailDraftStatus.DRAFT,
                    created_by=USER_ID,
                    created_at="2026-01-01T00:00:00Z",
                    updated_at="2026-01-01T00:00:00Z",
                ),
                simulated=True,
            )

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_follow_up_service] = lambda: MockService()
    try:
        from fastapi.testclient import TestClient
        response = TestClient(app).post(
            f"/api/v1/leads/{LEAD_ID}/follow-ups/generate",
            json={},
        )
        assert response.status_code == 201
        assert response.json()["draft"]["subject"] == "Test Subject"
        assert response.json()["simulated"] is True
    finally:
        app.dependency_overrides.clear()


def test_send_route_integration():
    app = create_app()
    user = make_user(role="sales_agent")

    class MockService:
        def send_draft(self, current_user, draft_id, request):
            return SimpleNamespace(
                draft_id=draft_id,
                status=EmailDraftStatus.SIMULATED,
                sent_at=None,
                provider_message_id=None,
                simulated=True,
                error=None,
            )

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_follow_up_service] = lambda: MockService()
    try:
        from fastapi.testclient import TestClient
        draft_id = uuid4()
        response = TestClient(app).post(
            f"/api/v1/leads/follow-ups/{draft_id}/send",
            json={"simulated": True},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "simulated"
        assert response.json()["simulated"] is True
    finally:
        app.dependency_overrides.clear()
