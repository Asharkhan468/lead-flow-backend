"""Regression tests for organization-wide duplicate checks and visibility."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.leads_routes import get_lead_service
from backend.auth.dependencies import get_current_user
from backend.database.repositories.lead_repository import LeadRepository
from backend.main import create_app
from backend.models.auth import AuthenticatedUser
from backend.services.lead_service import (
    DUPLICATE_CONFLICT_MESSAGE,
    LeadService,
)


def make_user(role: str, organization_id: UUID | None = None) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=uuid4(),
        email="user@example.com",
        organization_id=organization_id or uuid4(),
        role=role,
        is_active=True,
    )


def make_lead(
    organization_id: UUID,
    assigned_to: UUID,
    *,
    lead_id: UUID | None = None,
    email: str = "duplicate@example.com",
) -> dict:
    return {
        "id": str(lead_id or uuid4()),
        "organization_id": str(organization_id),
        "assigned_to": str(assigned_to),
        "full_name": "Private Prospect Name",
        "email": email,
        "company_name": "Private Prospect Company",
        "phone": "+1 555 010 2000",
        "website": "https://private-prospect.example",
        "status": "new",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }


class DuplicateRepository:
    def __init__(
        self,
        duplicates: list[dict],
        *,
        existing_lead: dict | None = None,
    ) -> None:
        self.duplicates = duplicates
        self.existing_lead = existing_lead

    def find_duplicates(self, _organization_id: UUID, **_kwargs) -> list[dict]:
        return self.duplicates

    def find_visible_duplicates(
        self,
        _organization_id: UUID,
        **_kwargs,
    ) -> list[dict]:
        return self.duplicates

    def get_by_id(self, _organization_id: UUID, _lead_id: UUID) -> dict | None:
        return self.existing_lead

    def create(self, *_args, **_kwargs):
        raise AssertionError("Duplicate lead must not be created")

    def update(self, *_args, **_kwargs):
        raise AssertionError("Duplicate lead must not be updated")

    def record_activity(self, *_args, **_kwargs) -> None:
        raise AssertionError("No activity should be recorded for a conflict")


def api_request(
    user: AuthenticatedUser,
    service: LeadService,
    method: str,
    url: str,
    **kwargs,
):
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_lead_service] = lambda: service
    try:
        with TestClient(app) as client:
            return client.request(method, url, **kwargs)
    finally:
        app.dependency_overrides.clear()


def test_sales_user_sees_duplicate_assigned_to_self() -> None:
    user = make_user("sales_agent")
    lead = make_lead(user.organization_id, user.id)
    service = LeadService(DuplicateRepository([lead]))

    is_duplicate, matches = service.check_duplicate(
        user,
        email=lead["email"],
        phone=None,
        website=None,
    )

    assert is_duplicate is True
    assert [match.id for match in matches] == [UUID(lead["id"])]
    assert matches[0].full_name == lead["full_name"]


def test_sales_user_cannot_probe_duplicate_assigned_to_another_agent() -> None:
    user = make_user("sales_agent")
    hidden_lead = make_lead(user.organization_id, uuid4())
    service = LeadService(DuplicateRepository([hidden_lead]))

    is_duplicate, matches = service.check_duplicate(
        user,
        email=hidden_lead["email"],
        phone=None,
        website=None,
    )

    assert is_duplicate is False
    assert matches == []


def test_duplicate_check_does_not_return_cross_organization_rows() -> None:
    user = make_user("admin")
    foreign_lead = make_lead(uuid4(), uuid4())
    service = LeadService(DuplicateRepository([foreign_lead]))

    is_duplicate, matches = service.check_duplicate(
        user,
        email=foreign_lead["email"],
        phone=None,
        website=None,
    )

    assert is_duplicate is False
    assert matches == []


@pytest.mark.parametrize("role", ["owner", "admin", "manager"])
def test_admin_owner_and_manager_can_see_organization_duplicate(role: str) -> None:
    user = make_user(role)
    lead = make_lead(user.organization_id, uuid4())
    service = LeadService(DuplicateRepository([lead]))

    is_duplicate, matches = service.check_duplicate(
        user,
        email=lead["email"],
        phone=None,
        website=None,
    )

    assert is_duplicate is True
    assert [match.id for match in matches] == [UUID(lead["id"])]


@pytest.mark.parametrize("role", ["sales_agent", "owner", "admin", "manager"])
def test_authorized_duplicate_check_api_returns_useful_match(role: str) -> None:
    user = make_user(role)
    assignee_id = user.id if role == "sales_agent" else uuid4()
    lead = make_lead(user.organization_id, assignee_id)
    service = LeadService(DuplicateRepository([lead]))

    response = api_request(
        user,
        service,
        "GET",
        "/api/v1/leads/check-duplicate",
        params={"email": lead["email"]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["is_duplicate"] is True
    assert [row["id"] for row in body["matches"]] == [lead["id"]]
    assert body["matches"][0]["full_name"] == lead["full_name"]


@pytest.mark.parametrize("operation", ["POST", "PATCH"])
@pytest.mark.parametrize("duplicate_owner", ["self", "another_sales_user"])
def test_create_and_update_conflicts_are_generic(
    operation: str,
    duplicate_owner: str,
    caplog,
) -> None:
    user = make_user("sales_agent")
    lead_id = uuid4()
    duplicate_assignee = user.id if duplicate_owner == "self" else uuid4()
    hidden_or_visible_lead = make_lead(
        user.organization_id,
        duplicate_assignee,
        email="conflict@example.com",
    )
    existing_lead = (
        make_lead(user.organization_id, user.id, lead_id=lead_id, email="old@example.com")
        if operation == "PATCH"
        else None
    )
    service = LeadService(
        DuplicateRepository(
            [hidden_or_visible_lead],
            existing_lead=existing_lead,
        )
    )
    if operation == "POST":
        url = "/api/v1/leads"
        body = {"full_name": "New Prospect", "email": "conflict@example.com"}
    else:
        url = f"/api/v1/leads/{lead_id}"
        body = {"email": "conflict@example.com"}

    response = api_request(user, service, operation, url, json=body)

    assert response.status_code == 409
    assert response.json() == {"detail": DUPLICATE_CONFLICT_MESSAGE}
    for private_value in (
        hidden_or_visible_lead["id"],
        hidden_or_visible_lead["full_name"],
        hidden_or_visible_lead["company_name"],
        hidden_or_visible_lead["assigned_to"],
        hidden_or_visible_lead["phone"],
        hidden_or_visible_lead["website"],
    ):
        assert private_value not in response.text
        assert private_value not in caplog.text


def test_duplicate_check_api_hides_inaccessible_match_and_details() -> None:
    user = make_user("sales_agent")
    hidden_lead = make_lead(user.organization_id, uuid4())
    service = LeadService(DuplicateRepository([hidden_lead]))

    response = api_request(
        user,
        service,
        "GET",
        "/api/v1/leads/check-duplicate",
        params={"email": hidden_lead["email"]},
    )

    assert response.status_code == 200
    assert response.json() == {"is_duplicate": False, "matches": []}
    for private_value in (
        hidden_lead["id"],
        hidden_lead["full_name"],
        hidden_lead["email"],
        hidden_lead["assigned_to"],
    ):
        assert private_value not in response.text


def test_repository_duplicate_query_is_organization_scoped() -> None:
    organization_id = uuid4()
    same_org_lead = make_lead(organization_id, uuid4())
    other_org_lead = make_lead(uuid4(), uuid4())

    class Query:
        def __init__(self) -> None:
            self.filters: list[tuple[str, str, str]] = []
            self.limit_value = 0

        def select(self, _columns: str = "*"):
            return self

        def eq(self, column: str, value: str):
            self.filters.append(("eq", column, value))
            return self

        def ilike(self, column: str, value: str):
            self.filters.append(("ilike", column, value))
            return self

        def limit(self, value: int):
            self.limit_value = value
            return self

        def execute(self):
            results = [same_org_lead, other_org_lead]
            for operation, column, value in self.filters:
                if operation == "eq":
                    results = [
                        row for row in results
                        if str(row.get(column)) == value
                    ]
                elif operation == "ilike":
                    needle = value.strip("%").lower()
                    results = [
                        row for row in results
                        if needle in str(row.get(column, "")).lower()
                    ]
            return SimpleNamespace(data=results[:self.limit_value])

    class Client:
        def __init__(self) -> None:
            self.query = Query()
            self.postgrest = SimpleNamespace(auth=lambda _token: None)

        def table(self, table_name: str):
            assert table_name == "leads"
            return self.query

    authenticated_client = Client()
    trusted_client = Client()
    repository = LeadRepository(
        authenticated_client,
        "test-token",
        trusted_client=trusted_client,
    )

    matches = repository.find_duplicates(
        organization_id,
        email=same_org_lead["email"],
        phone=None,
        website=None,
    )

    assert [row["id"] for row in matches] == [same_org_lead["id"]]
    assert (
        "eq",
        "organization_id",
        str(organization_id),
    ) in trusted_client.query.filters

    visible_matches = repository.find_visible_duplicates(
        organization_id,
        email=same_org_lead["email"],
        phone=None,
        website=None,
        assigned_to=UUID(same_org_lead["assigned_to"]),
    )

    assert [row["id"] for row in visible_matches] == [same_org_lead["id"]]
    assert (
        "eq",
        "assigned_to",
        same_org_lead["assigned_to"],
    ) in authenticated_client.query.filters
    assert (
        "eq",
        "assigned_to",
        same_org_lead["assigned_to"],
    ) not in trusted_client.query.filters
