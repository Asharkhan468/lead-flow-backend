"""Tests for Supabase JWT verification response compatibility."""

from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import Mock

import pytest

from backend.auth.jwt_verifier import JWTVerifier
from backend.config.settings import Settings
from backend.utils.exceptions import InvalidTokenError


def build_verifier(claims_response: object) -> JWTVerifier:
    client = Mock()
    client.auth.get_claims.return_value = claims_response
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="test-gemini-key",
    )
    return JWTVerifier(settings, client)


@pytest.mark.parametrize(
    "response",
    [
        lambda claims: {"claims": claims, "headers": {}, "signature": b"verified"},
        lambda claims: SimpleNamespace(claims=claims, headers={}, signature=b"verified"),
    ],
)
def test_verify_extracts_claims_from_supported_sdk_responses(response) -> None:
    claims = {
        "sub": str(uuid4()),
        "exp": 2_000_000_000,
        "aud": "authenticated",
        "iss": "https://project.supabase.co/auth/v1",
    }

    assert build_verifier(response(claims)).verify("header.payload.signature") == claims


@pytest.mark.parametrize(
    "claim_overrides",
    [
        {"iss": "https://other-project.supabase.co/auth/v1"},
        {"iss": None},
        {"aud": "other-audience"},
        {"aud": ["other-audience"]},
        {"aud": None},
    ],
)
def test_verify_rejects_wrong_or_missing_issuer_and_audience(
    claim_overrides: dict,
) -> None:
    claims = {
        "sub": str(uuid4()),
        "exp": 2_000_000_000,
        "aud": "authenticated",
        "iss": "https://project.supabase.co/auth/v1",
    }
    claims.update(claim_overrides)

    with pytest.raises(InvalidTokenError):
        build_verifier({"claims": claims}).verify("header.payload.signature")


def test_verify_accepts_configured_audience_in_audience_list() -> None:
    claims = {
        "sub": str(uuid4()),
        "exp": 2_000_000_000,
        "aud": ["other-audience", "authenticated"],
        "iss": "https://project.supabase.co/auth/v1",
    }

    assert build_verifier({"claims": claims}).verify(
        "header.payload.signature"
    ) == claims


@pytest.mark.parametrize(
    "claims",
    [
        None,
        [],
        {"sub": "not-a-uuid", "exp": 2_000_000_000},
        {"sub": str(uuid4())},
    ],
)
def test_verify_rejects_malformed_claims(claims) -> None:
    with pytest.raises(InvalidTokenError):
        build_verifier({"claims": claims}).verify("header.payload.signature")
