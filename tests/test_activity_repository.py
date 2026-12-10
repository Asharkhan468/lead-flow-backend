"""Activity repository privilege-minimizing behavior."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from postgrest import ReturnMethod

from backend.database.repositories.lead_repository import LeadRepository


class ActivityQuery:
    def __init__(self) -> None:
        self.payload: dict | None = None
        self.returning: ReturnMethod | None = None

    def insert(self, payload: dict, *, returning: ReturnMethod):
        self.payload = payload
        self.returning = returning
        return self

    def execute(self):
        return SimpleNamespace(data=None)


class ActivityClient:
    def __init__(self) -> None:
        self.query = ActivityQuery()
        self.postgrest = SimpleNamespace(auth=lambda _token: None)

    def table(self, table_name: str):
        assert table_name == "activities"
        return self.query

    def rpc(self, function_name: str, params: dict[str, Any]):
        raise AssertionError(f"Unexpected RPC operation: {function_name}, {params}")


def test_activity_insert_uses_minimal_return_and_trusted_context() -> None:
    client = ActivityClient()
    trusted_client = ActivityClient()
    repository = LeadRepository(
        client,
        "test-access-token",
        trusted_client=trusted_client,
    )
    organization_id = uuid4()
    lead_id = uuid4()
    actor_id = uuid4()

    repository.record_activity(
        organization_id,
        lead_id,
        actor_id,
        "lead_created",
        "Lead created",
        {"source": "lead_management"},
    )

    assert client.query.payload is None
    assert trusted_client.query.returning is ReturnMethod.minimal
    assert trusted_client.query.payload == {
        "organization_id": str(organization_id),
        "lead_id": str(lead_id),
        "actor_id": str(actor_id),
        "event_type": "lead_created",
        "description": "Lead created",
        "details": {"source": "lead_management"},
    }
