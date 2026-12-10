"""Ensure workflow writes never fall back to the authenticated PostgREST client."""

from types import SimpleNamespace
from uuid import uuid4

from backend.database.repositories.lead_repository import LeadRepository
from backend.database.repositories.qualification_repository import (
    QualificationRepository,
)
from backend.utils.exceptions import DatabaseOperationError


class Query:
    def __init__(self) -> None:
        self.payload = None
        self.filters: list[tuple[str, object]] = []
        self.actions: list[str] = []

    def insert(self, payload, **_kwargs):
        self.payload = payload
        self.actions.append("insert")
        return self

    def update(self, payload):
        self.payload = payload
        self.actions.append("update")
        return self

    def select(self, _columns="*"):
        self.actions.append("select")
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def lt(self, _column, _value):
        return self

    def execute(self):
        return SimpleNamespace(data=[{"id": "persisted"}])


class Client:
    def __init__(self) -> None:
        self.queries: dict[str, Query] = {}
        self.rpc_calls: list[tuple[str, dict]] = []
        self.postgrest = SimpleNamespace(auth=lambda _token: None)

    def table(self, table_name: str) -> Query:
        return self.queries.setdefault(table_name, Query())

    def rpc(self, function_name: str, params: dict):
        self.rpc_calls.append((function_name, params))
        return Query()


def test_duplicate_lookup_uses_trusted_client_and_organization_filter() -> None:
    organization_id = uuid4()
    lead = {
        "id": str(uuid4()),
        "organization_id": str(organization_id),
        "email": "duplicate@example.com",
    }

    class DuplicateQuery(Query):
        def ilike(self, column, pattern):
            self.filters.append((column, pattern))
            return self

        def limit(self, _value):
            return self

        def execute(self):
            return SimpleNamespace(data=[lead])

    authenticated_client = Client()
    trusted_client = Client()
    trusted_client.queries["leads"] = DuplicateQuery()
    repository = LeadRepository(
        authenticated_client,
        "request-token",
        trusted_client=trusted_client,
    )

    matches = repository.find_duplicates(
        organization_id,
        email=lead["email"],
        phone=None,
        website=None,
    )

    assert matches == [lead]
    assert authenticated_client.queries == {}
    assert (
        "organization_id",
        str(organization_id),
    ) in trusted_client.queries["leads"].filters


def test_duplicate_lookup_without_trusted_client_fails_closed() -> None:
    authenticated_client = Client()
    repository = LeadRepository(
        authenticated_client,
        "request-token",
    )

    try:
        repository.find_duplicates(
            uuid4(),
            email="duplicate@example.com",
            phone=None,
            website=None,
        )
    except DatabaseOperationError as exc:
        assert str(exc) == "Trusted database writes are not configured"
    else:
        raise AssertionError("Trusted duplicate lookup did not fail closed")

    assert authenticated_client.queries == {}


def test_lead_create_and_update_use_trusted_client() -> None:
    authenticated_client = Client()
    trusted_client = Client()
    repository = LeadRepository(
        authenticated_client,
        "request-token",
        trusted_client=trusted_client,
    )
    organization_id = uuid4()
    lead_id = uuid4()

    repository.create(
        organization_id,
        {"full_name": "Example", "email": "example@example.test"},
    )
    repository.update(
        organization_id,
        lead_id,
        {"email": "updated@example.test"},
    )
    repository.update_score_fields(
        organization_id,
        lead_id,
        lead_score=75,
        priority="high",
    )

    assert authenticated_client.queries == {}
    assert trusted_client.queries["leads"].actions == [
        "insert",
        "select",
        "update",
        "select",
        "update",
        "select",
    ]
    assert trusted_client.queries["leads"].payload == {
        "lead_score": 75,
        "priority": "high",
    }
    assert trusted_client.queries["leads"].filters == [
        ("organization_id", str(organization_id)),
        ("id", str(lead_id)),
        ("organization_id", str(organization_id)),
        ("id", str(lead_id)),
    ]


def test_analysis_writes_use_trusted_client() -> None:
    authenticated_client = Client()
    trusted_client = Client()
    repository = QualificationRepository(
        authenticated_client,
        trusted_client=trusted_client,
    )
    organization_id = uuid4()
    lead_id = uuid4()
    analysis_id = uuid4()

    repository.create_analysis({
        "organization_id": str(organization_id),
        "lead_id": str(lead_id),
        "analysis_status": "processing",
    })
    repository.update_analysis(
        organization_id,
        lead_id,
        analysis_id,
        {"analysis_status": "completed"},
    )

    assert authenticated_client.queries == {}
    assert trusted_client.queries["lead_analyses"].actions == [
        "insert",
        "select",
        "update",
        "select",
    ]
    assert trusted_client.queries["lead_analyses"].filters == [
        ("organization_id", str(organization_id)),
        ("lead_id", str(lead_id)),
        ("id", str(analysis_id)),
    ]
