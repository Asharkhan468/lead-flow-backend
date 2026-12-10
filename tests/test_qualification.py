"""Deterministic scoring and authorization-aware qualification tests."""

import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from google import genai
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from pydantic import ValidationError as PydanticValidationError

from backend.config.settings import Settings
from backend.api.qualification_routes import get_qualification_service
from backend.auth.dependencies import get_current_user
from backend.main import create_app
from backend.models.auth import AuthenticatedUser
from backend.models.icp_evidence import EvidenceSource, ICPEvidence
from backend.models.scoring import EvidenceStatus, FitClassification
from backend.schemas.qualification import GeminiAnalysisOutput
from backend.services.gemini_analysis_service import GeminiAnalysisService
from backend.services.qualification_service import QualificationService
from backend.services.scoring_service import CRITERIA, score_icp
from backend.utils.exceptions import (
    AIProviderRateLimitError,
    ConflictError,
    DatabaseOperationError,
    ExternalServiceError,
    ResourceNotFoundError,
)


ORG_ID = UUID("10000000-0000-0000-0000-000000000001")
LEAD_ID = UUID("30000000-0000-0000-0000-000000000001")


def app_settings(*, gemini_key: str | None = "test-gemini-key") -> Settings:
    return Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY=gemini_key,
        _env_file=None,
    )


def all_positive_evidence() -> ICPEvidence:
    return ICPEvidence.model_validate({
        "service_fit": {"value": True, "evidence": "Service confirmed"},
        "industry_fit": {"value": True, "evidence": "Industry confirmed"},
        "active_campaign_count": {"value": 2, "evidence": "Two active campaigns"},
        "website_lead_capture": {"value": True, "evidence": "Form verified"},
        "decision_maker_involved": {"value": True, "evidence": "Director attended"},
        "verified_tools": {"value": ["HubSpot"], "evidence": "Tool confirmed"},
        "workflow_automation_gap": {"value": True, "evidence": "Manual assignment"},
    })


def test_score_applies_exact_weights_and_complete_classification() -> None:
    result = score_icp(all_positive_evidence())

    assert sum(weight for _, weight in CRITERIA) == 100
    assert result.total_score == 100
    assert result.is_complete is True
    assert result.fit_classification == FitClassification.EXCELLENT
    assert result.criteria_breakdown["industry_fit"].points_possible == 20


def test_unknown_and_mismatched_facts_are_distinguished() -> None:
    evidence = ICPEvidence.model_validate({
        "service_fit": {"value": False, "evidence": "Service not offered"},
        "active_campaign_count": {"value": 1, "evidence": "One campaign confirmed"},
        "verified_tools": {"value": [], "evidence": "No tools reported"},
    })

    result = score_icp(evidence)

    assert result.total_score == 0
    assert result.is_complete is False
    assert result.fit_classification == FitClassification.INSUFFICIENT_DATA
    assert result.criteria_breakdown["service_fit"].status is EvidenceStatus.MISMATCHED
    assert result.criteria_breakdown["active_campaign_count"].status is EvidenceStatus.MISMATCHED
    assert result.criteria_breakdown["website_lead_capture"].status is EvidenceStatus.UNKNOWN


def test_complete_lead_fields_are_extracted_before_deterministic_scoring() -> None:
    requirements = (
        "US-based B2B marketing agency running 3 active campaigns. "
        "Website lead capture form confirmed. Founder joins sales calls. "
        "Uses HubSpot CRM. Lead assignment is currently manual."
    )
    extracted = ICPEvidence.model_validate({
        "service_fit": {
            "value": True,
            "evidence": "PPC management",
            "source_field": EvidenceSource.SERVICE_REQUIRED,
        },
        "industry_fit": {
            "value": True,
            "evidence": "US-based B2B marketing agency",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "active_campaign_count": {
            "value": 3,
            "evidence": "3 active campaigns",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "website_lead_capture": {
            "value": True,
            "evidence": "Website lead capture form confirmed",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "decision_maker_involved": {
            "value": True,
            "evidence": "Founder joins sales calls",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "verified_tools": {
            "value": ["HubSpot"],
            "evidence": "Uses HubSpot CRM",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "workflow_automation_gap": {
            "value": True,
            "evidence": "Lead assignment is currently manual",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    gemini = StubGeminiService(extracted_evidence=extracted)
    service, _lead_repo, _qualification_repo = make_service(
        gemini=gemini,
        lead_data={
            "service_required": "Paid advertising / PPC management",
            "industry": "Digital Marketing Agency",
            "requirements": requirements,
            "employee_count": 12,
            "website": "https://agency.example",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID)

    assert result.score.total_score == 100
    assert result.score.is_complete is True
    assert result.score.priority == "high"
    assert len(gemini.extraction_calls) == 1
    assert all(
        result.score.criteria_breakdown[name]["source_field"]
        and result.score.criteria_breakdown[name]["evidence"]
        for name, _ in CRITERIA
    )


def test_partial_lead_fields_score_only_supported_facts() -> None:
    extracted = ICPEvidence.model_validate({
        "verified_tools": {
            "value": ["HubSpot"],
            "evidence": "We use HubSpot CRM",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(extracted_evidence=extracted),
        lead_data={
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
            "requirements": "We use HubSpot CRM.",
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.total_score == 10
    assert result.is_complete is False
    assert result.priority == "unclassified"
    assert result.criteria_breakdown["verified_tools"]["status"] == "matched"
    assert result.criteria_breakdown["service_fit"]["status"] == "unknown"


def test_explicit_evidence_is_not_overridden_by_ai_extraction() -> None:
    explicit = ICPEvidence.model_validate({
        "service_fit": {
            "value": False,
            "evidence": "Reviewer marked the requested service out of scope",
        },
    })
    extracted = ICPEvidence.model_validate({
        "service_fit": {
            "value": True,
            "evidence": "PPC management",
            "source_field": EvidenceSource.SERVICE_REQUIRED,
        },
    })
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(extracted_evidence=extracted),
        lead_data={
            "service_required": "PPC management",
            "requirements": "Looking for paid campaign support.",
            "icp_evidence": explicit.model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    service_fit = result.criteria_breakdown["service_fit"]
    assert service_fit["status"] == "mismatched"
    assert service_fit["points_awarded"] == 0
    assert service_fit["evidence"] == "Reviewer marked the requested service out of scope"
    assert service_fit["source_field"] == "icp_evidence"


def test_missing_website_does_not_create_website_lead_capture_evidence() -> None:
    extracted = ICPEvidence.model_validate({
        "active_campaign_count": {
            "value": 3,
            "evidence": "3 active campaigns",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(extracted_evidence=extracted),
        lead_data={
            "website": None,
            "requirements": "We run 3 active campaigns.",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.total_score == 15
    assert result.criteria_breakdown["website_lead_capture"]["status"] == "unknown"


def test_company_name_does_not_substitute_for_unknown_industry() -> None:
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(),
        lead_data={
            "company_name": "Digital Marketing Partners",
            "industry": None,
            "requirements": "We would like to discuss improving our sales process.",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.criteria_breakdown["industry_fit"]["status"] == "unknown"
    assert result.criteria_breakdown["industry_fit"]["points_awarded"] == 0


def test_absent_decision_maker_information_remains_unknown() -> None:
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(),
        lead_data={
            "requirements": "We need help improving lead workflow.",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.criteria_breakdown["decision_maker_involved"]["status"] == "unknown"
    assert result.criteria_breakdown["decision_maker_involved"]["points_awarded"] == 0


def test_explicit_workflow_automation_gap_receives_its_weight() -> None:
    extracted = ICPEvidence.model_validate({
        "workflow_automation_gap": {
            "value": True,
            "evidence": "Lead assignment is currently manual",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    service, _lead_repo, _qualification_repo = make_service(
        gemini=StubGeminiService(extracted_evidence=extracted),
        lead_data={
            "requirements": "Lead assignment is currently manual.",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.total_score == 15
    assert result.criteria_breakdown["workflow_automation_gap"]["status"] == "matched"
    assert result.criteria_breakdown["workflow_automation_gap"]["source_field"] == "requirements"


def test_completely_empty_lead_remains_unknown_without_ai_call() -> None:
    gemini = StubGeminiService()
    service, _lead_repo, _qualification_repo = make_service(
        gemini=gemini,
        lead_data={
            "company_name": None,
            "industry": None,
            "service_required": None,
            "requirements": None,
            "website": None,
            "employee_count": None,
            "monthly_budget": None,
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )

    result = service.score(make_user(), LEAD_ID).score

    assert result.total_score == 0
    assert result.priority == "unclassified"
    assert result.fit_classification == FitClassification.INSUFFICIENT_DATA
    assert result.is_complete is False
    assert not gemini.extraction_calls


def test_evidence_values_require_a_supporting_note_and_campaign_count_is_strict() -> None:
    with pytest.raises(PydanticValidationError):
        ICPEvidence.model_validate({
            "service_fit": {"value": True},
        })

    with pytest.raises(PydanticValidationError):
        ICPEvidence.model_validate({
            "active_campaign_count": {"value": True, "evidence": "Invalid count"},
        })

    with pytest.raises(PydanticValidationError):
        ICPEvidence.model_validate({
            "verified_tools": {"value": ["  "], "evidence": "Blank tool"},
        })


class MockLeadRepository:
    def __init__(self, *, assigned_to: UUID | None = None) -> None:
        self.lead = {
            "id": str(LEAD_ID),
            "organization_id": str(ORG_ID),
            "assigned_to": str(assigned_to) if assigned_to else None,
            "industry": "Marketing",
            "service_required": "Performance marketing",
            "employee_count": 20,
            "monthly_budget": "5000",
            "currency": "USD",
            "requirements": "Improve lead routing",
            "urgency": "This quarter",
            "lead_source": "website",
            "icp_evidence": all_positive_evidence().model_dump(mode="json"),
        }
        self.get_calls: list[tuple[UUID, UUID]] = []
        self.updates: list[dict] = []
        self.activities: list[tuple] = []

    def get_by_id(self, organization_id: UUID, lead_id: UUID):
        self.get_calls.append((organization_id, lead_id))
        if organization_id == ORG_ID and lead_id == LEAD_ID:
            return self.lead
        return None

    def update(self, organization_id, lead_id, values):
        self.updates.append(values)
        return {**self.lead, **values}

    def update_score_fields(
        self,
        organization_id,
        lead_id,
        *,
        lead_score,
        priority,
    ):
        values = {"lead_score": lead_score, "priority": priority}
        self.updates.append(values)
        self.lead.update(values)
        return self.lead

    def record_activity(self, *args):
        self.activities.append(args)


class MockQualificationRepository:
    def __init__(self) -> None:
        self.scores: list[dict] = []
        self.score_insert_values: list[dict] = []
        self.analyses: list[dict] = []
        self.updates: list[dict] = []
        self.stale_calls: list[tuple] = []

    def get_latest_score(self, organization_id, lead_id):
        return next(
            (
                score
                for score in reversed(self.scores)
                if score["organization_id"] == str(organization_id)
                and score["lead_id"] == str(lead_id)
            ),
            None,
        )

    def create_score(self, values):
        self.score_insert_values.append(dict(values))
        existing = next(
            (
                score
                for score in self.scores
                if all(score.get(key) == value for key, value in values.items())
            ),
            None,
        )
        if existing is not None:
            return existing
        row = {
            **values,
            "id": str(uuid4()),
            "created_at": "2026-01-01T00:00:00Z",
        }
        self.scores.append(row)
        return row

    def create_analysis(self, values):
        row = {
            **values,
            "created_at": "2026-01-01T00:00:00Z",
        }
        self.analyses.append(row)
        return row

    def fail_stale_processing(self, organization_id, lead_id, *, created_before):
        self.stale_calls.append((organization_id, lead_id, created_before))

    def update_analysis(self, organization_id, lead_id, analysis_id, values):
        self.updates.append(values)
        row = next((item for item in self.analyses if item["id"] == str(analysis_id)), None)
        if row is None:
            return None
        row.update(values)
        return row

    def get_history(self, organization_id, lead_id, *, limit=20):
        return self.scores[:limit], self.analyses[:limit]


class StubGeminiService:
    is_configured = True

    def __init__(
        self,
        result: GeminiAnalysisOutput | None = None,
        *,
        extracted_evidence: ICPEvidence | None = None,
        error=None,
    ) -> None:
        self.result = result or GeminiAnalysisOutput(
            qualification="qualified",
            buying_intent="high",
            recommended_priority="high",
            summary="The lead meets the stated qualification criteria.",
            extracted_requirements=["Improve lead routing"],
            identified_problems=["Manual assignment"],
            workflow_gaps=["No automatic routing"],
            missing_information=[],
            suggested_next_action="Schedule a discovery call.",
            confidence=0.9,
        )
        self.extracted_evidence = extracted_evidence or ICPEvidence()
        self.extraction_calls: list[dict] = []
        self.error = error

    def extract_icp_evidence(self, lead):
        self.extraction_calls.append(lead)
        return self.extracted_evidence

    def analyze(self, _lead, _score):
        if self.error:
            raise self.error
        return self.result


def make_user(role: str = "owner", *, user_id: UUID | None = None) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user_id or uuid4(),
        email="member@example.com",
        organization_id=ORG_ID,
        role=role,
        is_active=True,
    )


def make_service(
    *,
    assigned_to: UUID | None = None,
    gemini=None,
    lead_data: dict | None = None,
):
    lead_repo = MockLeadRepository(assigned_to=assigned_to)
    if lead_data:
        lead_repo.lead.update(lead_data)
    qualification_repo = MockQualificationRepository()
    service = QualificationService(
        lead_repo,
        qualification_repo,
        gemini or StubGeminiService(),
        app_settings(),
    )
    return service, lead_repo, qualification_repo


def test_score_persistence_uses_trusted_tenant_and_updates_lead() -> None:
    service, lead_repo, qualification_repo = make_service()

    result = service.score(make_user(), LEAD_ID)

    insert_values = qualification_repo.score_insert_values[0]
    persisted = qualification_repo.scores[0]
    assert set(insert_values) == {
        "total_score",
        "priority",
        "is_complete",
        "scoring_version",
        "organization_id",
        "lead_id",
        "criteria_breakdown",
    }
    assert persisted["organization_id"] == str(ORG_ID)
    assert persisted["lead_id"] == str(LEAD_ID)
    assert persisted["total_score"] == 100
    assert set(persisted) == {
        "total_score",
        "priority",
        "is_complete",
        "scoring_version",
        "organization_id",
        "lead_id",
        "criteria_breakdown",
        "id",
        "created_at",
    }
    assert "analysis_id" not in persisted
    assert "fit_classification" not in persisted
    assert (
        persisted["criteria_breakdown"]["_score_metadata"]["fit_classification"]
        == "excellent"
    )
    assert lead_repo.updates == [{"lead_score": 100, "priority": "high"}]
    assert result.score.id == UUID(persisted["id"])
    assert result.score.fit_classification == FitClassification.EXCELLENT
    assert lead_repo.activities[0][3] == "lead_score_recalculated"


def test_identical_recalculations_reuse_the_latest_score_record() -> None:
    service, _lead_repo, qualification_repo = make_service()

    first = service.score(make_user(), LEAD_ID)
    second = service.score(make_user(), LEAD_ID)

    assert first.score.id == second.score.id
    assert len(qualification_repo.scores) == 1
    assert len(qualification_repo.score_insert_values) == 1


def test_concurrent_duplicate_insert_returns_existing_snapshot() -> None:
    service, _lead_repo, qualification_repo = make_service()
    existing = service.score(make_user(), LEAD_ID).score
    qualification_repo.get_latest_score = lambda *_args: None

    result = service.score(make_user(), LEAD_ID).score

    assert result.id == existing.id
    assert len(qualification_repo.scores) == 1
    assert len(qualification_repo.score_insert_values) == 2


def test_score_retrieval_returns_the_persisted_history() -> None:
    service, _lead_repo, _qualification_repo = make_service()
    user = make_user()

    calculated = service.score(user, LEAD_ID)
    history = service.history(user, LEAD_ID)

    assert len(history.scores) == 1
    assert history.scores[0].id == calculated.score.id
    assert history.scores[0].fit_classification == FitClassification.EXCELLENT
    assert history.analyses == []


def test_qualification_history_without_records_returns_empty_arrays() -> None:
    app = create_app()
    user = make_user()
    service, _lead_repo, _qualification_repo = make_service()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_qualification_service] = lambda: service
    try:
        response = TestClient(app).get(
            f"/api/v1/leads/{LEAD_ID}/qualification"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "lead_id": str(LEAD_ID),
        "scores": [],
        "analyses": [],
    }


def test_qualification_history_route_rejects_invalid_lead_id() -> None:
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: make_user()
    app.dependency_overrides[get_qualification_service] = lambda: None
    try:
        response = TestClient(app).get(
            "/api/v1/leads/not-a-uuid/qualification",
            headers={"Authorization": "Bearer test-token"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_qualification_history_route_requires_authentication() -> None:
    response = TestClient(create_app()).get(
        f"/api/v1/leads/{LEAD_ID}/qualification"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_invalid_lead_id_and_other_organization_are_not_found() -> None:
    service, lead_repo, qualification_repo = make_service()

    with pytest.raises(ResourceNotFoundError):
        service.score(make_user(), uuid4())
    assert qualification_repo.scores == []

    other_org_user = make_user()
    other_org_user.organization_id = uuid4()
    with pytest.raises(ResourceNotFoundError):
        service.score(other_org_user, LEAD_ID)
    assert lead_repo.get_calls[-1][0] == other_org_user.organization_id
    assert qualification_repo.scores == []


def test_unassigned_sales_user_cannot_analyze_lead() -> None:
    user = make_user("sales_agent")
    service, _lead_repo, qualification_repo = make_service(assigned_to=uuid4())

    with pytest.raises(ResourceNotFoundError):
        service.analyze(user, LEAD_ID)

    assert qualification_repo.analyses == []


def test_history_reads_are_scoped_to_trusted_organization() -> None:
    service, lead_repo, _qualification_repo = make_service()

    service.history(make_user("manager"), LEAD_ID)

    assert lead_repo.get_calls == [(ORG_ID, LEAD_ID)]


def test_analysis_persists_score_and_ai_output_separately() -> None:
    service, lead_repo, qualification_repo = make_service()

    result = service.analyze(make_user(), LEAD_ID)

    analysis = qualification_repo.analyses[0]
    score = qualification_repo.scores[0]
    assert analysis["analysis_status"] == "completed"
    assert analysis["qualification"] == "qualified"
    assert analysis["icp_score_snapshot"]["total_score"] == 100
    assert "_score_metadata" in score["criteria_breakdown"]
    assert "analysis_id" not in score
    assert result.analysis.id == UUID(analysis["id"])
    assert result.score.total_score == 100
    assert result.score.fit_classification == FitClassification.EXCELLENT
    assert lead_repo.activities[-1][3] == "lead_analyzed"


def test_analysis_failure_is_persisted_without_success_fallback() -> None:
    provider_error = ExternalServiceError("Gemini failed")
    service, _lead_repo, qualification_repo = make_service(
        gemini=StubGeminiService(error=provider_error),
    )

    with pytest.raises(ExternalServiceError):
        service.analyze(make_user(), LEAD_ID)

    assert qualification_repo.analyses[0]["analysis_status"] == "failed"
    assert qualification_repo.analyses[0]["error_code"] == "provider_error"
    assert qualification_repo.updates[-1] == {
        "analysis_status": "failed",
        "error_code": "provider_error",
    }


def test_concurrent_analysis_is_rejected_by_unique_processing_conflict() -> None:
    class PostgresUniqueViolation(Exception):
        code = "23505"

    service, _lead_repo, qualification_repo = make_service()

    def raise_unique_violation(_values):
        raise DatabaseOperationError("Database operation failed") from PostgresUniqueViolation()

    qualification_repo.create_analysis = raise_unique_violation

    with pytest.raises(ConflictError, match="already in progress"):
        service.analyze(make_user(), LEAD_ID)

    assert qualification_repo.scores == []


def test_missing_gemini_configuration_does_not_create_analysis() -> None:
    lead_repo = MockLeadRepository()
    qualification_repo = MockQualificationRepository()
    gemini = GeminiAnalysisService(app_settings(gemini_key=None))
    service = QualificationService(
        lead_repo,
        qualification_repo,
        gemini,
        app_settings(gemini_key=None),
    )

    with pytest.raises(ExternalServiceError):
        service.analyze(make_user(), LEAD_ID)

    assert qualification_repo.analyses == []


class FakeModels:
    def __init__(self, *, text: str | None = None, error=None) -> None:
        self.text = text
        self.error = error
        self.request = None

    def generate_content(self, **kwargs):
        self.request = kwargs
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.text)


class FakeGeminiClient:
    def __init__(self, models: FakeModels) -> None:
        self.models = models


def valid_ai_json() -> str:
    return json.dumps({
        "qualification": "qualified",
        "buying_intent": "high",
        "recommended_priority": "high",
        "summary": "The lead appears to be a strong potential fit.",
        "extracted_requirements": ["Improve lead routing"],
        "identified_problems": ["Manual assignment"],
        "workflow_gaps": ["No automatic routing"],
        "missing_information": [],
        "suggested_next_action": "Schedule discovery.",
        "confidence": 0.9,
    })


def test_gemini_extracts_only_cited_evidence_from_permitted_fields() -> None:
    extraction = ICPEvidence.model_validate({
        "verified_tools": {
            "value": ["HubSpot"],
            "evidence": "We use HubSpot CRM",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
        "workflow_automation_gap": {
            "value": True,
            "evidence": "lead assignment is manual",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    models = FakeModels(text=extraction.model_dump_json())
    service = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(models),
    )

    result = service.extract_icp_evidence({
        "company_name": "Private Company",
        "website": "https://private.example",
        "email": "private@example.com",
        "phone": "+1 555 010 2030",
        "requirements": "We use HubSpot CRM and lead assignment is manual.",
    })
    prompt = models.request["contents"]

    assert result.verified_tools.value == ["HubSpot"]
    assert result.workflow_automation_gap.value is True
    assert models.request["config"].response_json_schema == (
        service._gemini_response_schema(ICPEvidence)
    )
    assert models.request["config"].response_schema is None
    assert models.request["config"].temperature == 0
    assert "private@example.com" not in prompt
    assert "+1 555 010 2030" not in prompt
    assert "company_name and website are identification-only" in prompt
    assert "https://private.example" in prompt


def test_gemini_rejects_uncited_company_name_and_campaign_values() -> None:
    unsupported_company_fact = ICPEvidence.model_validate({
        "industry_fit": {
            "value": True,
            "evidence": "Digital Marketing Partners",
            "source_field": EvidenceSource.COMPANY_NAME,
        },
    })
    service = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(
            FakeModels(text=unsupported_company_fact.model_dump_json())
        ),
    )
    with pytest.raises(ExternalServiceError, match="cannot be verified"):
        service.extract_icp_evidence({
            "company_name": "Digital Marketing Partners",
            "industry": "Marketing agency",
        })

    unsupported_campaign_count = ICPEvidence.model_validate({
        "active_campaign_count": {
            "value": 5,
            "evidence": "3 active campaigns",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    service = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(
            FakeModels(text=unsupported_campaign_count.model_dump_json())
        ),
    )
    with pytest.raises(ExternalServiceError, match="unsupported campaign count"):
        service.extract_icp_evidence({
            "requirements": "We run 3 active campaigns.",
        })


def test_gemini_uses_structured_output_and_excludes_contact_information() -> None:
    models = FakeModels(text=valid_ai_json())
    service = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(models),
    )
    lead = {
        "full_name": "Private Name",
        "email": "private@example.com",
        "phone": "+1 555 010 2030",
        "company_name": "Private Company",
        "website": "https://private.example",
        "industry": "Marketing",
        "requirements": "Please contact private@example.com",
    }

    output = service.analyze(lead, score_icp(all_positive_evidence()))
    prompt = models.request["contents"]

    assert output.qualification == "qualified"
    assert models.request["model"] == "gemini-3.5-flash-lite"
    assert models.request["config"].response_json_schema == (
        service._gemini_response_schema(GeminiAnalysisOutput)
    )
    assert models.request["config"].response_schema is None
    assert "private@example.com" not in prompt
    assert "+1 555 010 2030" not in prompt
    assert "Private Name" not in prompt
    assert "Private Company" not in prompt


def test_gemini_rate_limits_and_invalid_structured_output_are_explicit() -> None:
    provider_error = genai_errors.ClientError(
        400,
        {"message": "structured request rejected"},
        None,
    )
    limited = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(
            FakeModels(error=genai_errors.ClientError(429, {}, None))
        ),
    )
    with pytest.raises(AIProviderRateLimitError):
        limited.analyze({}, score_icp(ICPEvidence()))

    failed_request = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(FakeModels(error=provider_error)),
    )
    with pytest.raises(ExternalServiceError, match="request failed"):
        failed_request.analyze({}, score_icp(ICPEvidence()))

    invalid = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(FakeModels(text='{"qualification":"qualified"}')),
    )
    with pytest.raises(ExternalServiceError, match="invalid structured"):
        invalid.analyze({}, score_icp(ICPEvidence()))


@pytest.mark.parametrize("response_model", [ICPEvidence, GeminiAnalysisOutput])
def test_gemini_schema_is_recursive_and_preserves_structured_fields(
    response_model,
) -> None:
    schema = GeminiAnalysisService._gemini_response_schema(response_model)

    def schema_nodes(value):
        if isinstance(value, dict):
            yield value
            for item in value.values():
                yield from schema_nodes(item)
        elif isinstance(value, list):
            for item in value:
                yield from schema_nodes(item)

    nodes = list(schema_nodes(schema))
    all_keys = {key for node in nodes for key in node}

    assert "additionalProperties" not in all_keys
    assert "additional_properties" not in all_keys
    assert "minLength" not in all_keys
    assert "maxLength" not in all_keys
    assert "default" not in all_keys
    assert "properties" in all_keys
    assert "enum" in all_keys
    assert "anyOf" in all_keys
    assert any(node.get("type") == "array" for node in nodes)
    if response_model is GeminiAnalysisOutput:
        assert schema["required"]


@pytest.mark.parametrize("response_model", [ICPEvidence, GeminiAnalysisOutput])
def test_installed_gemini_sdk_serializes_schema_without_network(
    monkeypatch: pytest.MonkeyPatch,
    response_model,
) -> None:
    client = genai.Client(api_key="local-test-key")
    captured: dict = {}

    class NetworkCallIntercepted(Exception):
        pass

    def intercept_request(method, path, body, http_options=None):
        captured["method"] = method
        captured["path"] = path
        captured["body"] = body
        captured["http_options"] = http_options
        raise NetworkCallIntercepted()

    monkeypatch.setattr(client._api_client, "request", intercept_request)
    service = GeminiAnalysisService(app_settings(), client=client)

    with pytest.raises(NetworkCallIntercepted):
        service._generate_text("synthetic schema check", response_model, temperature=0)

    schema = captured["body"]["generationConfig"]["responseJsonSchema"]

    def schema_nodes(value):
        if isinstance(value, dict):
            yield value
            for item in value.values():
                yield from schema_nodes(item)
        elif isinstance(value, list):
            for item in value:
                yield from schema_nodes(item)

    nodes = list(schema_nodes(schema))
    all_keys = {key for node in nodes for key in node}

    assert captured["method"] == "post"
    assert captured["path"].endswith("gemini-3.5-flash-lite:generateContent")
    assert "additional_properties" not in all_keys
    assert "additionalProperties" not in all_keys
    assert "minLength" not in all_keys
    assert "maxLength" not in all_keys
    assert "default" not in all_keys
    assert "properties" in all_keys
    assert "enum" in all_keys
    assert "responseSchema" not in captured["body"]["generationConfig"]
    assert captured["body"]["generationConfig"]["responseMimeType"] == (
        "application/json"
    )


def test_malformed_evidence_response_returns_validation_error() -> None:
    service = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(FakeModels(text='{"verified_tools":')),
    )

    with pytest.raises(
        ExternalServiceError,
        match="invalid structured ICP evidence",
    ):
        service.extract_icp_evidence({
            "requirements": "We use a business process.",
        })


def test_gemini_timeout_is_explicit() -> None:
    timed_out = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(FakeModels(error=TimeoutError())),
    )

    with pytest.raises(ExternalServiceError, match="timed out"):
        timed_out.analyze({}, score_icp(ICPEvidence()))

    timed_out = GeminiAnalysisService(
        app_settings(),
        client=FakeGeminiClient(
            FakeModels(error=httpx.ReadTimeout("request timed out"))
        ),
    )
    with pytest.raises(ExternalServiceError, match="timed out"):
        timed_out.analyze({}, score_icp(ICPEvidence()))


def test_qualification_routes_are_registered() -> None:
    paths = create_app().openapi()["paths"]

    assert "/api/v1/leads/{lead_id}/qualification" in paths
    assert "/api/v1/leads/{lead_id}/qualification/score" in paths
    assert "/api/v1/leads/{lead_id}/qualification/analyze" in paths


def test_score_route_returns_persisted_result_and_hides_unassigned_lead() -> None:
    app = create_app()
    user = make_user("sales_agent")
    service, _lead_repo, _qualification_repo = make_service(assigned_to=user.id)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_qualification_service] = lambda: service
    try:
        response = TestClient(app).post(
            f"/api/v1/leads/{LEAD_ID}/qualification/score"
        )
        assert response.status_code == 201
        assert response.json()["score"]["total_score"] == 100

        unassigned_service, _, _ = make_service(assigned_to=uuid4())
        app.dependency_overrides[get_qualification_service] = (
            lambda: unassigned_service
        )
        denied = TestClient(app).post(
            f"/api/v1/leads/{LEAD_ID}/qualification/score"
        )
    finally:
        app.dependency_overrides.clear()

    assert denied.status_code == 404


def test_analyze_route_completes_with_stale_processing_cleanup() -> None:
    app = create_app()
    user = make_user()
    service, _lead_repo, qualification_repo = make_service()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_qualification_service] = lambda: service
    try:
        response = TestClient(app).post(
            f"/api/v1/leads/{LEAD_ID}/qualification/analyze"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["analysis"]["analysis_status"] == "completed"
    assert len(qualification_repo.analyses) == 1
    assert qualification_repo.stale_calls[0][0:2] == (ORG_ID, LEAD_ID)


def test_score_route_returns_deterministic_score_from_grounded_ai_evidence() -> None:
    app = create_app()
    user = make_user("owner")
    extracted = ICPEvidence.model_validate({
        "workflow_automation_gap": {
            "value": True,
            "evidence": "Lead assignment is currently manual",
            "source_field": EvidenceSource.REQUIREMENTS,
        },
    })
    service, _, _ = make_service(
        gemini=StubGeminiService(extracted_evidence=extracted),
        lead_data={
            "requirements": "Lead assignment is currently manual.",
            "icp_evidence": ICPEvidence().model_dump(mode="json"),
        },
    )
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_qualification_service] = lambda: service
    try:
        response = TestClient(app).post(
            f"/api/v1/leads/{LEAD_ID}/qualification/score"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    score = response.json()["score"]
    assert score["total_score"] == 15
    assert score["is_complete"] is False
    assert score["criteria_breakdown"]["workflow_automation_gap"] == {
        "points_possible": 15,
        "points_awarded": 15,
        "status": "matched",
        "evidence": "Lead assignment is currently manual",
        "source_field": "requirements",
    }
