"""Mocked repository behavior tests."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from backend.database.repositories.organization_repository import OrganizationRepository
from backend.database.repositories.qualification_repository import (
    QualificationRepository,
)
from backend.models.organization import OrganizationUpdate
from backend.utils.exceptions import DatabaseOperationError


class MockQuery:
    def __init__(self, data: list[dict]) -> None:
        self.data = data
        self.calls: list[tuple[str, object]] = []

    def select(self, _columns: str = "*") -> "MockQuery":
        return self

    def eq(self, column: str, value: object) -> "MockQuery":
        self.calls.append(("eq", (column, value)))
        return self

    def limit(self, value: int) -> "MockQuery":
        self.calls.append(("limit", value))
        return self

    def update(self, values: dict) -> "MockQuery":
        self.calls.append(("update", values))
        return self

    def execute(self) -> SimpleNamespace:
        return SimpleNamespace(data=self.data)


class MockTable:
    def __init__(self, data: list[dict]) -> None:
        self.query = MockQuery(data)

    def select(self, columns: str = "*") -> MockQuery:
        return self.query.select(columns)

    def update(self, values: dict) -> MockQuery:
        return self.query.update(values)


class MockClient:
    def __init__(self, data: list[dict]) -> None:
        self.table_instance = MockTable(data)
        self.requested_table: str | None = None

    def table(self, table_name: str) -> MockTable:
        self.requested_table = table_name
        return self.table_instance


def test_organization_get_by_id() -> None:
    organization_id = uuid4()
    client = MockClient([{"id": str(organization_id), "name": "Example"}])
    repository = OrganizationRepository(client)

    result = repository.get_by_id(organization_id)

    assert result["name"] == "Example"
    assert client.requested_table == "organizations"


def test_organization_update_uses_partial_payload() -> None:
    organization_id = uuid4()
    client = MockClient([{"id": str(organization_id), "name": "Updated"}])
    repository = OrganizationRepository(client)

    result = repository.update(
        organization_id,
        OrganizationUpdate(name="Updated"),
    )

    assert result["name"] == "Updated"
    assert ("update", {"name": "Updated"}) in client.table_instance.query.calls


def test_database_errors_are_normalized() -> None:
    class FailingQuery:
        def eq(self, _column: str, _value: object) -> "FailingQuery":
            return self

        def limit(self, _value: int) -> "FailingQuery":
            return self

        def execute(self) -> None:
            raise RuntimeError("database unavailable")

    class FailingTable:
        def select(self, _columns: str = "*") -> FailingQuery:
            return FailingQuery()

    class FailingClient:
        def table(self, _table_name: str) -> FailingTable:
            return FailingTable()

    repository = OrganizationRepository(FailingClient())

    try:
        repository.get_by_id(uuid4())
    except DatabaseOperationError as exc:
        assert str(exc) == "Database operation failed"
    else:
        raise AssertionError("DatabaseOperationError was not raised")


def test_score_creation_uses_idempotent_rls_checked_rpc() -> None:
    score = {"id": str(uuid4()), "total_score": 50}

    class RpcQuery:
        def execute(self):
            return SimpleNamespace(data=[score])

    class RpcClient:
        function_name = None
        params = None

        def rpc(self, function_name, params):
            self.function_name = function_name
            self.params = params
            return RpcQuery()

        def table(self, table_name: str):
            raise AssertionError(f"Unexpected table operation: {table_name}")

    client = RpcClient()
    trusted_client = RpcClient()
    repository = QualificationRepository(client, trusted_client=trusted_client)
    values = {
        "organization_id": str(uuid4()),
        "lead_id": str(uuid4()),
        "total_score": 50,
        "priority": "medium",
        "criteria_breakdown": {"industry_fit": {"status": "matched"}},
        "scoring_version": "icp-v1",
        "is_complete": False,
    }

    result = repository.create_score(values)

    assert result == score
    assert client.function_name is None
    assert trusted_client.function_name == "create_lead_score_once"
    assert trusted_client.params == {
        f"p_{key}": value
        for key, value in values.items()
    }


def test_stale_analysis_update_uses_existing_nullable_error_code_column() -> None:
    class AnalysisQuery:
        def __init__(self) -> None:
            self.payload = None
            self.filters: list[tuple[str, tuple[str, object]]] = []

        def update(self, payload):
            self.payload = payload
            return self

        def eq(self, column, value):
            self.filters.append(("eq", (column, value)))
            return self

        def lt(self, column, value):
            self.filters.append(("lt", (column, value)))
            return self

        def execute(self):
            return SimpleNamespace(data=None)

    class AnalysisClient:
        def __init__(self) -> None:
            self.query = AnalysisQuery()

        def table(self, table_name):
            assert table_name == "lead_analyses"
            return self.query

        def rpc(self, function_name: str, params: dict[str, Any]):
            raise AssertionError(f"Unexpected RPC operation: {function_name}, {params}")

    client = AnalysisClient()
    trusted_client = AnalysisClient()
    repository = QualificationRepository(client, trusted_client=trusted_client)
    organization_id = uuid4()
    lead_id = uuid4()
    created_before = "2026-12-03T00:00:00+00:00"

    repository.fail_stale_processing(
        organization_id,
        lead_id,
        created_before=created_before,
    )

    assert client.query.payload is None
    assert trusted_client.query.payload == {
        "analysis_status": "failed",
        "error_code": "analysis_timeout",
    }
    assert trusted_client.query.filters == [
        ("eq", ("organization_id", str(organization_id))),
        ("eq", ("lead_id", str(lead_id))),
        ("eq", ("analysis_status", "processing")),
        ("lt", ("created_at", created_before)),
    ]
