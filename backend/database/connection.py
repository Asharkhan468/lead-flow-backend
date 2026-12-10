"""Supabase client factory."""

import base64
import binascii
import json
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

from supabase import Client, create_client

from backend.config.settings import Settings, get_settings
from backend.utils.exceptions import ConfigurationError, DatabaseConnectionError


class RequestScopedSupabaseClient:
    def __init__(self, client: Client, access_token: str) -> None:
        self._postgrest = client.postgrest.schema("public")
        self._postgrest.auth(access_token)

    @property
    def postgrest(self) -> Any:
        return self._postgrest

    def table(self, table_name: str) -> Any:
        return self._postgrest.from_(table_name)

    def rpc(self, function_name: str, params: dict[str, Any]) -> Any:
        return self._postgrest.rpc(function_name, params)


@lru_cache(maxsize=1)
def _create_supabase_client(url: str, key: str) -> Client:
    """Create and cache one Supabase client for the supplied credentials."""
    try:
        return create_client(url, key)
    except Exception as exc:
        raise DatabaseConnectionError(
            "Supabase client initialization failed"
        ) from exc


def get_supabase_client(settings: Settings | None = None) -> Client:
    """Return a reusable official Supabase client."""
    active_settings = settings or get_settings()

    if not active_settings.supabase_url or not active_settings.supabase_key:
        raise ConfigurationError("Supabase URL and key are required")

    return _create_supabase_client(
        active_settings.supabase_url,
        active_settings.supabase_key,
    )


def get_service_role_supabase_client(settings: Settings | None = None) -> Client:
    """Return a server-only client for writes authorized by FastAPI services."""
    active_settings = settings or get_settings()
    service_role_key = active_settings.supabase_service_role_key
    if (
        not active_settings.supabase_url
        or not service_role_key
        or not service_role_key.strip()
    ):
        raise ConfigurationError(
            "Supabase service-role key is required for trusted database writes"
        )
    service_role_key = service_role_key.strip()
    if service_role_key == active_settings.supabase_key:
        raise ConfigurationError(
            "SUPABASE_SERVICE_ROLE_KEY must not reuse SUPABASE_KEY"
        )

    if not service_role_key.startswith("sb_secret_"):
        token_parts = service_role_key.split(".")
        if len(token_parts) != 3:
            raise ConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY must be a Supabase service-role key"
            )
        try:
            # This sanity check rejects key mix-ups; Supabase verifies the JWT signature.
            payload_part = token_parts[1]
            payload_part += "=" * (-len(payload_part) % 4)
            claims = json.loads(base64.urlsafe_b64decode(payload_part))
        except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
            raise ConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY must be a valid service-role JWT"
            ) from exc
        if not isinstance(claims, dict) or claims.get("role") != "service_role":
            raise ConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY must have the service_role claim"
            )

        project_ref = claims.get("ref")
        hostname = urlparse(active_settings.supabase_url).hostname or ""
        url_project_ref = (
            hostname.split(".", 1)[0]
            if hostname.endswith(".supabase.co")
            else None
        )
        if (
            isinstance(project_ref, str)
            and url_project_ref is not None
            and project_ref != url_project_ref
        ):
            raise ConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY does not match SUPABASE_URL"
            )

    return _create_supabase_client(
        active_settings.supabase_url,
        service_role_key,
    )


def get_authenticated_supabase_client(
    settings: Settings,
    access_token: str,
) -> RequestScopedSupabaseClient:
    """Return a request-local PostgREST client without mutating shared auth headers."""
    if not access_token:
        raise ConfigurationError("An access token is required")
    try:
        return RequestScopedSupabaseClient(
            get_supabase_client(settings),
            access_token,
        )
    except Exception as exc:
        if isinstance(exc, ConfigurationError):
            raise
        raise DatabaseConnectionError(
            "Authenticated Supabase client initialization failed"
        ) from exc


def reset_supabase_client() -> None:
    """Clear the cached client; intended for tests and controlled reloads."""
    _create_supabase_client.cache_clear()
