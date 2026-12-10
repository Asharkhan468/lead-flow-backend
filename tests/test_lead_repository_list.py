"""Lead list repository query tests."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from backend.database.repositories.lead_repository import LeadRepository


class Query:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def select(self, columns="*", count=None):
        self.calls.append(("select", columns, count))
        return self

    def eq(self, column, value):
        self.calls.append(("eq", column, value))
        return self

    def ilike(self, column, pattern):
        self.calls.append(("ilike", column, pattern))
        return self

    def gte(self, column, value):
        self.calls.append(("gte", column, value))
        return self

    def lte(self, column, value):
        self.calls.append(("lte", column, value))
        return self

    def or_(self, filters):
        self.calls.append(("or", filters))
        return self

    def order(self, column, desc=False):
        self.calls.append(("order", column, desc))
        return self

    def range(self, start, end):
        self.calls.append(("range", start, end))
        return self

    def execute(self):
        return SimpleNamespace(data=[], count=0)


class FakeClient:
    def __init__(self) -> None:
        self.query = Query()
        self.postgrest = SimpleNamespace(auth=lambda _token: None)

    def table(self, table_name: str):
        assert table_name == "leads"
        return self.query

    def rpc(self, function_name: str, params: dict[str, Any]):
        raise AssertionError(f"Unexpected RPC operation: {function_name}, {params}")


def test_list_query_scopes_tenant_and_applies_pagination_and_filters() -> None:
    client = FakeClient()
    repository = LeadRepository(client, "test-access-token")
    organization_id = uuid4()
    assigned_to = uuid4()

    rows, total = repository.list(
        organization_id=organization_id,
        assigned_to=assigned_to,
        page=2,
        page_size=20,
        sort_by="created_at",
        sort_order="desc",
        search=None,
        status="new",
        industry="Technology",
        source=None,
        company_name=None,
        priority="high",
        created_from=None,
        created_to=None,
    )

    assert rows == []
    assert total == 0
    assert ("select", "*", "exact") in client.query.calls
    assert ("eq", "organization_id", str(organization_id)) in client.query.calls
    assert ("eq", "assigned_to", str(assigned_to)) in client.query.calls
    assert ("eq", "priority", "high") in client.query.calls
    assert ("range", 20, 39) in client.query.calls
