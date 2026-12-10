"""Mocked end-to-end authentication and lead-list flow."""

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.auth.dependencies import get_settings
from backend.config.settings import Settings
from backend.main import create_app


class FakeQuery:
    def __init__(self, table_name: str, user_row: dict, client) -> None:
        self.table_name = table_name
        self.user_row = user_row
        self.client = client
        self.filters: list[tuple[str, object]] = []

    def select(self, columns="*", count=None):
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def limit(self, _value):
        return self

    def order(self, _column, desc=False):
        return self

    def range(self, _start, _end):
        return self

    def execute(self):
        if self.table_name == "users":
            return SimpleNamespace(data=[self.user_row], count=None)
        assert self.table_name == "leads"
        assert (
            "organization_id",
            self.user_row["organization_id"],
        ) in self.filters
        return SimpleNamespace(data=[], count=0)


class FakeClient:
    def __init__(self, user_row: dict, user_id: str) -> None:
        self.user_row = user_row
        self.user_id = user_id
        self.authenticated_tokens: list[str] = []
        self.auth = SimpleNamespace(get_claims=self.get_claims)
        self.postgrest = SimpleNamespace(auth=self.set_auth)

    def get_claims(self, token: str):
        assert token == "header.payload.signature"
        return {
            "claims": {
                "sub": self.user_id,
                "exp": 2_000_000_000,
                "aud": "authenticated",
                "iss": "https://project.supabase.co/auth/v1",
            },
            "headers": {},
            "signature": b"verified-by-sdk",
        }

    def set_auth(self, token: str) -> None:
        self.authenticated_tokens.append(token)

    def table(self, table_name: str):
        return FakeQuery(table_name, self.user_row, self)


def test_authenticated_lead_list_flow_is_tenant_scoped(monkeypatch) -> None:
    user_id = str(uuid4())
    organization_id = str(uuid4())
    user_row = {
        "id": user_id,
        "organization_id": organization_id,
        "email": "member@example.com",
        "role": "admin",
        "is_active": True,
    }
    client = FakeClient(user_row, user_id)
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
        _env_file=None,
    )
    monkeypatch.setattr(
        "backend.auth.dependencies.get_supabase_client",
        lambda _settings: client,
    )
    monkeypatch.setattr(
        "backend.auth.dependencies.get_authenticated_supabase_client",
        lambda _settings, _token: client,
    )
    monkeypatch.setattr(
        "backend.api.leads_routes.get_authenticated_supabase_client",
        lambda _settings, _token: client,
    )

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        response = TestClient(app).get(
            "/api/v1/leads",
            headers={"Authorization": "Bearer header.payload.signature"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["pagination"]["total"] == 0
    assert client.authenticated_tokens
    assert set(client.authenticated_tokens) == {"header.payload.signature"}
