"""Lead API error handling and route integration tests."""

import logging
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.leads_routes import get_lead_service
from backend.auth.dependencies import get_current_user
from backend.main import create_app
from backend.models.auth import AuthenticatedUser
from backend.schemas.lead import LeadListResponse, Pagination
from backend.utils.exceptions import DatabaseOperationError, ExternalServiceError


def test_lead_list_route_uses_authenticated_context() -> None:
    user = AuthenticatedUser(
        id=uuid4(),
        email="member@example.com",
        organization_id=uuid4(),
        role="admin",
        is_active=True,
    )

    class FakeLeadService:
        def list(self, current_user, filters):
            assert current_user.organization_id == user.organization_id
            assert filters.page == 1
            return LeadListResponse(
                success=True,
                data=[],
                pagination=Pagination(
                    page=1,
                    page_size=20,
                    total=0,
                    total_pages=0,
                ),
            )

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_lead_service] = FakeLeadService
    try:
        response = TestClient(app).get("/api/v1/leads")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == 0


def test_lead_list_without_bearer_token_is_unauthorized() -> None:
    response = TestClient(create_app()).get("/api/v1/leads")

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "field", "value"),
    [
        ("post", "lead_score", 95),
        ("post", "priority", "high"),
        ("post", "qualification_status", "qualified"),
        ("post", "icp_evidence", {"service_fit": {"value": True, "evidence": "verified"}}),
        ("patch", "lead_score", 95),
        ("patch", "priority", "high"),
        ("patch", "qualification_status", "qualified"),
        ("patch", "icp_evidence", {"service_fit": {"value": True, "evidence": "verified"}}),
    ],
)
def test_lead_api_rejects_system_controlled_fields(
    method: str,
    field: str,
    value: object,
) -> None:
    user = AuthenticatedUser(
        id=uuid4(),
        email="member@example.com",
        organization_id=uuid4(),
        role="admin",
        is_active=True,
    )

    class UnexpectedLeadService:
        def create(self, *_args, **_kwargs):
            raise AssertionError("Invalid lead request reached the service")

        def update(self, *_args, **_kwargs):
            raise AssertionError("Invalid lead request reached the service")

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_lead_service] = lambda: UnexpectedLeadService()
    request = TestClient(app)
    body = {"full_name": "Jane Doe", "email": "jane@example.com"}
    if method == "patch":
        body = {}
    body[field] = value
    try:
        if method == "post":
            response = request.post("/api/v1/leads", json=body)
        else:
            response = request.patch(f"/api/v1/leads/{uuid4()}", json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_health_endpoint_returns_only_liveness_status() -> None:
    response = TestClient(create_app()).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_generic_database_error_logs_safe_cause_chain_and_stack(caplog) -> None:
    app = create_app()

    @app.get("/_test/database-failure")
    def database_failure():
        secret_text = "Bearer " + "do-not-log-this"
        try:
            raise RuntimeError(secret_text)
        except RuntimeError as cause:
            raise DatabaseOperationError("Database operation failed") from cause

    with caplog.at_level(logging.ERROR, logger="leadflow_ai.api"):
        response = TestClient(app).get("/_test/database-failure")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "The data service is unavailable. Please try again."
    }
    assert "DatabaseOperationError->RuntimeError" in caplog.text
    assert "stack_trace=" in caplog.text
    assert "do-not-log-this" not in caplog.text


def test_permission_error_logs_only_allowlisted_database_message(caplog) -> None:
    app = create_app()

    @app.get("/_test/permission-failure")
    def permission_failure():
        class FakeAPIError(Exception):
            code = "42501"
            message = 'new row violates row-level security policy for table "activities"'
            details = "sensitive row data"

        try:
            raise FakeAPIError()
        except FakeAPIError as cause:
            raise DatabaseOperationError("Database operation failed") from cause

    with caplog.at_level(logging.ERROR, logger="leadflow_ai.api"):
        response = TestClient(app).get("/_test/permission-failure")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "The data service is unavailable. Please try again."
    }
    assert "new row violates row-level security policy for table" in caplog.text
    assert "sensitive row data" not in caplog.text


def test_postgrest_error_logs_diagnostics_with_sensitive_values_redacted(caplog) -> None:
    app = create_app()

    @app.get("/_test/postgrest-failure")
    def postgrest_failure():
        class FakeAPIError(Exception):
            code = "PGRST204"
            message = (
                "Could not find the 'unexpected_column' column of "
                "'lead_scores' in the schema cache"
            )
            details = "Affected contact: private@example.com"
            hint = "api_key=local-test-secret; reload schema cache"

        try:
            raise FakeAPIError()
        except FakeAPIError as cause:
            raise DatabaseOperationError("Database operation failed") from cause

    with caplog.at_level(logging.ERROR, logger="leadflow_ai.api"):
        response = TestClient(app).get("/_test/postgrest-failure")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "The data service is unavailable. Please try again."
    }
    assert "database_error_codes=PGRST204" in caplog.text
    assert "message=Could not find the 'unexpected_column' column" in caplog.text
    assert "details=Affected contact: [redacted-email]" in caplog.text
    assert "hint=api_key=[redacted]; reload schema cache" in caplog.text
    assert "private@example.com" not in caplog.text
    assert "local-test-secret" not in caplog.text


def test_unexpected_error_is_logged_and_returns_generic_response(caplog) -> None:
    app = create_app()

    @app.get("/_test/unexpected-failure")
    def unexpected_failure():
        raise ValueError("unexpected failure")

    with caplog.at_level(logging.ERROR, logger="leadflow_ai.api"):
        response = TestClient(app, raise_server_exceptions=False).get(
            "/_test/unexpected-failure"
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "An internal service error occurred"}
    assert "ValueError" in caplog.text


def test_external_service_error_logs_original_cause(caplog) -> None:
    app = create_app()

    @app.get("/_test/gemini-failure")
    def gemini_failure():
        try:
            raise RuntimeError(
                "api_key=local-test-secret structured output request rejected"
            )
        except RuntimeError as cause:
            raise ExternalServiceError("Gemini analysis request failed") from cause

    with caplog.at_level(logging.ERROR, logger="leadflow_ai.api"):
        response = TestClient(app).get("/_test/gemini-failure")

    assert response.status_code == 503
    assert response.json() == {"detail": "AI analysis service is unavailable"}
    assert "ExternalServiceError" in caplog.text
    assert "RuntimeError: api_key=[redacted] structured output request rejected" in caplog.text
    assert "local-test-secret" not in caplog.text
