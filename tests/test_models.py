"""Pydantic model validation tests."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.models.analysis import LeadAnalysisCreate
from backend.models.automation import AutomationRuleCreate
from backend.models.email_draft import EmailDraft, EmailDraftCreate, EmailDraftStatus
from backend.models.lead import LeadCreate, LeadPriority, LeadStatus, QualificationStatus
from backend.models.organization import OrganizationCreate
from backend.models.scoring import LeadScoreCreate
from backend.models.user import UserCreate, UserRole


def test_organization_create() -> None:
    organization = OrganizationCreate(name="Example Agency")
    assert organization.name == "Example Agency"


def test_invalid_email() -> None:
    with pytest.raises(ValidationError):
        LeadCreate(
            organization_id=uuid4(),
            full_name="Example Lead",
            email="not-an-email",
        )


def test_invalid_lead_score() -> None:
    with pytest.raises(ValidationError):
        LeadCreate(
            organization_id=uuid4(),
            full_name="Example Lead",
            email="lead@example.com",
            lead_score=101,
        )


def test_negative_employee_count() -> None:
    with pytest.raises(ValidationError):
        LeadCreate(
            organization_id=uuid4(),
            full_name="Example Lead",
            email="lead@example.com",
            employee_count=-1,
        )


def test_negative_budget() -> None:
    with pytest.raises(ValidationError):
        LeadCreate(
            organization_id=uuid4(),
            full_name="Example Lead",
            email="lead@example.com",
            monthly_budget="-1",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("qualification_status", "unknown"),
        ("priority", "urgent"),
        ("status", "closed"),
    ],
)
def test_invalid_lead_status(field: str, value: str) -> None:
    values = {
        "organization_id": uuid4(),
        "full_name": "Example Lead",
        "email": "lead@example.com",
    }
    values[field] = value
    with pytest.raises(ValidationError):
        LeadCreate(**values)


def test_missing_required_fields() -> None:
    with pytest.raises(ValidationError):
        LeadCreate()


def test_enum_values() -> None:
    lead = LeadCreate(
        organization_id=uuid4(),
        full_name="Example Lead",
        email="lead@example.com",
        qualification_status=QualificationStatus.QUALIFIED,
        priority=LeadPriority.HIGH,
        status=LeadStatus.CONTACTED,
    )
    assert lead.status == "contacted"


def test_user_role_validation() -> None:
    user = UserCreate(
        id=uuid4(),
        organization_id=uuid4(),
        email="user@example.com",
        role=UserRole.MANAGER,
    )
    assert user.role == "manager"
    owner = UserCreate(
        id=uuid4(),
        organization_id=uuid4(),
        email="owner@example.com",
        role=UserRole.OWNER,
    )
    assert owner.role == "owner"
    with pytest.raises(ValidationError):
        UserCreate(
            id=uuid4(),
            organization_id=uuid4(),
            email="user@example.com",
            role="unknown_role",
        )


def test_analysis_and_score_ranges() -> None:
    organization_id = uuid4()
    lead_id = uuid4()
    analysis = LeadAnalysisCreate(
        organization_id=organization_id,
        lead_id=lead_id,
        confidence="0.75",
    )
    assert str(analysis.confidence) == "0.75"

    score = LeadScoreCreate(
        organization_id=organization_id,
        lead_id=lead_id,
        total_score=80,
    )
    assert score.total_score == 80

    with pytest.raises(ValidationError):
        LeadScoreCreate(
            organization_id=organization_id,
            lead_id=lead_id,
            total_score=-1,
        )


def test_email_draft_and_automation_models() -> None:
    organization_id = uuid4()
    lead_id = uuid4()
    draft = EmailDraftCreate(
        organization_id=organization_id,
        lead_id=lead_id,
        recipient="jane@example.com",
        status=EmailDraftStatus.DRAFT,
    )
    assert draft.status == "draft"
    assert draft.recipient == "jane@example.com"
    assert draft.organization_id == organization_id
    assert draft.lead_id == lead_id

    # Verify EmailDraft (full response model) includes all Module 6 fields
    from backend.models.email_draft import EmailDraft
    full_draft = EmailDraft(
        id=uuid4(),
        organization_id=organization_id,
        lead_id=lead_id,
        recipient="jane@example.com",
        subject="Hello",
        body="Body",
        status=EmailDraftStatus.APPROVED,
        created_by=uuid4(),
        approved_by=uuid4(),
        approved_at=None,
        sent_at=None,
        provider_message_id=None,
        error_details={},
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    assert full_draft.recipient == "jane@example.com"
    assert full_draft.sent_at is None
    assert full_draft.provider_message_id is None
    assert full_draft.error_details == {}
    assert full_draft.status == "approved"

    rule = AutomationRuleCreate(
        organization_id=organization_id,
        name="Demo rule",
    )
    assert rule.is_enabled is False


def test_email_draft_status_enum_includes_follow_up_states() -> None:
    assert EmailDraftStatus.SENT == "sent"
    assert EmailDraftStatus.SIMULATED == "simulated"
    assert EmailDraftStatus.FAILED == "failed"
    assert EmailDraftStatus.MANUALLY_SENT == "manually_sent"
    assert EmailDraftStatus.DRAFT == "draft"
    assert EmailDraftStatus.APPROVED == "approved"
    assert EmailDraftStatus.REJECTED == "rejected"
    assert EmailDraftStatus.PENDING_REVIEW == "pending_review"
