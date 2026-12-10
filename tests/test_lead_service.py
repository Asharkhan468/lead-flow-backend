"""Isolated lead service and tenant-security tests."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from backend.models.auth import AuthenticatedUser
from backend.models.icp_evidence import ICPEvidence
from backend.schemas.lead import LeadCreate, LeadUpdate
from backend.services.lead_service import LeadService
from backend.utils.exceptions import (
    AuthorizationError,
    DatabaseOperationError,
    DuplicateLeadError,
    OrganizationAccessError,
    ResourceNotFoundError,
)


class MockLeadRepository:
    def __init__(self, lead: dict | None = None) -> None:
        self.lead = lead
        self.activities: list[dict] = []

    def find_duplicates(self, _org_id, **_kwargs) -> list[dict]:
        return []

    def find_visible_duplicates(self, _org_id, **_kwargs) -> list[dict]:
        return []

    def create(self, org_id, values) -> dict:
        return {
            "id": str(uuid4()),
            "organization_id": str(org_id),
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            **values,
        }

    def get_by_id(self, org_id, lead_id):
        if self.lead:
            return self.lead
        return None

    def update(self, org_id, lead_id, values):
        if self.lead:
            return {**self.lead, **values}
        return None

    def delete(self, org_id, lead_id) -> bool:
        return self.lead is not None

    def record_activity(self, *args, **kwargs) -> None:
        self.activities.append({"args": args, "kwargs": kwargs})

    def list(self, **kwargs):
        return ([self.lead] if self.lead else [], 1 if self.lead else 0)


def trusted_user(role: str, organization_id=None) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=uuid4(),
        email="user@example.com",
        organization_id=organization_id or uuid4(),
        role=role,
        is_active=True,
    )


def test_create_lead_records_activity() -> None:
    repository = MockLeadRepository()
    service = LeadService(repository)
    user = trusted_user("owner")

    lead = service.create(
        user,
        LeadCreate(full_name="Jane Doe", email="jane@example.com"),
    )

    assert lead.organization_id == user.organization_id
    activity = repository.activities[0]["args"]
    assert activity[0] == user.organization_id
    assert activity[1] == lead.id
    assert activity[2] == user.id
    assert activity[3] == "lead_created"


def test_create_lead_defaults_to_empty_icp_evidence_without_gemini() -> None:
    repository = MockLeadRepository()

    lead = LeadService(repository).create(
        trusted_user("owner"),
        LeadCreate(
            full_name="Jane Doe",
            email="jane@example.com",
        ),
    )

    assert lead.icp_evidence == ICPEvidence()


def test_sales_created_lead_is_assigned_to_creator() -> None:
    user = trusted_user("sales_agent")

    lead = LeadService(MockLeadRepository()).create(
        user,
        LeadCreate(full_name="Jane Doe", email="jane@example.com"),
    )

    assert lead.assigned_to == user.id


def test_duplicate_create_is_rejected() -> None:
    repository = MockLeadRepository()
    repository.find_duplicates = lambda *_args, **_kwargs: [{"id": str(uuid4())}]
    service = LeadService(repository)

    with pytest.raises(DuplicateLeadError):
        service.create(
            trusted_user("owner"),
            LeadCreate(full_name="Jane", email="jane@example.com"),
        )


def test_sales_duplicate_check_does_not_expose_unassigned_lead_data() -> None:
    user = trusted_user("sales_agent")
    repository = MockLeadRepository()
    repository.find_visible_duplicates = lambda *_args, **_kwargs: [{
        "id": str(uuid4()),
        "organization_id": str(user.organization_id),
        "assigned_to": str(uuid4()),
    }]
    service = LeadService(repository)

    is_duplicate, matches = service.check_duplicate(
        user,
        email="jane@example.com",
        phone=None,
        website=None,
    )

    assert is_duplicate is False
    assert matches == []


def test_cross_tenant_lead_is_not_found() -> None:
    lead_org = uuid4()
    repository = MockLeadRepository({
        "id": str(uuid4()),
        "organization_id": str(uuid4()),
        "full_name": "Jane",
        "email": "jane@example.com",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    })
    service = LeadService(repository)

    with pytest.raises(ResourceNotFoundError):
        service.get(trusted_user("owner", lead_org), uuid4())


def test_sales_agent_cannot_read_unassigned_lead() -> None:
    lead_id = uuid4()
    repository = MockLeadRepository({
        "id": str(lead_id),
        "organization_id": str(uuid4()),
        "full_name": "Jane",
        "email": "jane@example.com",
        "assigned_to": str(uuid4()),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    })
    service = LeadService(repository)
    user = trusted_user("sales_agent")
    user.organization_id = UUID(str(repository.lead["organization_id"]))

    with pytest.raises(ResourceNotFoundError):
        service.get(user, lead_id)


def test_sales_agent_cannot_change_assignment() -> None:
    lead_id = uuid4()
    org_id = uuid4()
    user = trusted_user("sales_agent", org_id)
    repository = MockLeadRepository({
        "id": str(lead_id),
        "organization_id": str(org_id),
        "full_name": "Jane",
        "email": "jane@example.com",
        "assigned_to": str(user.id),
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    })

    with pytest.raises(AuthorizationError):
        LeadService(repository).update(
            user,
            lead_id,
            LeadUpdate(assigned_to=uuid4()),
        )


def test_sales_agent_cannot_assign_lead_to_another_user() -> None:
    org_id = uuid4()
    user = trusted_user("sales_agent", org_id)

    with pytest.raises(AuthorizationError):
        LeadService(MockLeadRepository()).create(
            user,
            LeadCreate(
                full_name="Jane",
                email="jane@example.com",
                assigned_to=uuid4(),
            ),
        )


def test_status_update_uses_status_activity_type() -> None:
    lead_id = uuid4()
    org_id = uuid4()
    user = trusted_user("manager", org_id)
    repository = MockLeadRepository({
        "id": str(lead_id),
        "organization_id": str(org_id),
        "full_name": "Jane",
        "email": "jane@example.com",
        "status": "new",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    })

    LeadService(repository).update(
        user,
        lead_id,
        LeadUpdate(status="contacted"),
    )

    assert repository.activities[-1]["args"][3] == "lead_status_changed"


def test_retry_after_activity_failure_does_not_create_duplicate_lead() -> None:
    class PersistedLeadRepository(MockLeadRepository):
        def __init__(self) -> None:
            super().__init__()
            self.leads: list[dict] = []
            self.create_count = 0

        def find_duplicates(self, org_id, *, email, **_kwargs) -> list[dict]:
            return [
                row for row in self.leads
                if row["organization_id"] == str(org_id)
                and row["email"].lower() == str(email).lower()
            ]

        def create(self, org_id, values) -> dict:
            self.create_count += 1
            row = super().create(org_id, values)
            self.leads.append(row)
            return row

        def record_activity(self, *_args, **_kwargs) -> None:
            raise DatabaseOperationError("Activity tracking failed")

    repository = PersistedLeadRepository()
    service = LeadService(repository)
    user = trusted_user("owner")
    request = LeadCreate(full_name="Jane", email="jane@example.com")

    with pytest.raises(DatabaseOperationError):
        service.create(user, request)

    assert len(repository.leads) == 1
    with pytest.raises(DuplicateLeadError):
        service.create(user, request)

    assert repository.create_count == 1
