"""Tests for the Supabase client factory."""

import base64
import json
from unittest.mock import Mock

import pytest

from backend.config.settings import Settings
from backend.database.connection import (
    get_authenticated_supabase_client,
    get_service_role_supabase_client,
    get_supabase_client,
    reset_supabase_client,
)
from backend.utils.exceptions import (
    ConfigurationError,
    DatabaseConnectionError,
)


def make_test_jwt(role: str, ref: str = "project") -> str:
    payload = json.dumps({"role": role, "ref": ref}).encode()
    encoded_payload = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    return f"header.{encoded_payload}.signature"


@pytest.fixture(autouse=True)
def clear_client_cache() -> None:
    reset_supabase_client()
    yield
    reset_supabase_client()


def test_database_client_initialization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_client = Mock()
    create_client = Mock(return_value=mock_client)
    monkeypatch.setattr(
        "backend.database.connection.create_client",
        create_client,
    )
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
    )

    client = get_supabase_client(settings)

    assert client is mock_client
    create_client.assert_called_once_with(
        "https://project.supabase.co",
        "test-anon-key",
    )


def test_service_role_client_uses_only_the_configured_server_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_client = Mock()
    create_client = Mock(return_value=mock_client)
    monkeypatch.setattr(
        "backend.database.connection.create_client",
        create_client,
    )
    service_role_key = make_test_jwt("service_role")
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        SUPABASE_SERVICE_ROLE_KEY=service_role_key,
        _env_file=None,
    )

    client = get_service_role_supabase_client(settings)

    assert client is mock_client
    create_client.assert_called_once_with(
        "https://project.supabase.co",
        service_role_key,
    )


def test_service_role_client_accepts_supabase_secret_key_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_client = Mock()
    create_client = Mock(return_value=mock_client)
    monkeypatch.setattr(
        "backend.database.connection.create_client",
        create_client,
    )
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        SUPABASE_SERVICE_ROLE_KEY="sb_secret_test-value",
        _env_file=None,
    )

    client = get_service_role_supabase_client(settings)

    assert client is mock_client
    create_client.assert_called_once_with(
        "https://project.supabase.co",
        "sb_secret_test-value",
    )


def test_missing_service_role_key_blocks_trusted_writes() -> None:
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        _env_file=None,
    )

    with pytest.raises(ConfigurationError):
        get_service_role_supabase_client(settings)


@pytest.mark.parametrize(
    "service_role_key",
    [
        "test-anon-key",
        make_test_jwt("anon"),
        make_test_jwt("service_role", ref="another-project"),
        "not-a-service-role-key",
    ],
)
def test_invalid_service_role_key_is_rejected_before_client_creation(
    monkeypatch: pytest.MonkeyPatch,
    service_role_key: str,
) -> None:
    create_client = Mock()
    monkeypatch.setattr(
        "backend.database.connection.create_client",
        create_client,
    )
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        SUPABASE_SERVICE_ROLE_KEY=service_role_key,
        _env_file=None,
    )

    with pytest.raises(ConfigurationError):
        get_service_role_supabase_client(settings)

    create_client.assert_not_called()


def test_missing_database_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
    )
    object.__setattr__(settings, "supabase_url", "")
    object.__setattr__(settings, "supabase_key", "")

    with pytest.raises(ConfigurationError):
        get_supabase_client(settings)


def test_database_initialization_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_create_client(_url: str, _key: str) -> None:
        raise RuntimeError("network unavailable")

    monkeypatch.setattr(
        "backend.database.connection.create_client",
        fail_create_client,
    )
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
    )

    with pytest.raises(DatabaseConnectionError):
        get_supabase_client(settings)


def test_authenticated_client_uses_request_local_postgrest_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_postgrest = Mock()
    request_postgrest.from_.return_value = "request-local-query"
    request_postgrest.rpc.return_value = "request-local-rpc"
    shared_postgrest = Mock()
    shared_postgrest.schema.return_value = request_postgrest
    shared_client = Mock(postgrest=shared_postgrest)
    monkeypatch.setattr(
        "backend.database.connection.get_supabase_client",
        lambda _settings: shared_client,
    )
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
    )

    client = get_authenticated_supabase_client(settings, "request-token")

    shared_postgrest.schema.assert_called_once_with("public")
    request_postgrest.auth.assert_called_once_with("request-token")
    shared_postgrest.auth.assert_not_called()
    assert client.table("leads") == "request-local-query"
    assert client.rpc("create_lead_score_once", {"p_total_score": 50}) == (
        "request-local-rpc"
    )
    request_postgrest.rpc.assert_called_once_with(
        "create_lead_score_once",
        {"p_total_score": 50},
    )
