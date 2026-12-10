
"""Cryptographic Supabase access-token verification."""

from typing import Any
from uuid import UUID

import jwt
from supabase import Client

from backend.config.settings import Settings
from backend.utils.exceptions import InvalidTokenError, TokenExpiredError


class JWTVerifier:
    def __init__(self, settings: Settings, supabase_client: Client) -> None:
        self.settings = settings
        self.supabase_client = supabase_client

    def verify(self, token: str) -> dict[str, Any]:
        if not token or token.count(".") != 2:
            raise InvalidTokenError("Invalid access token")

        try:
            claims_response = self.supabase_client.auth.get_claims(token)

            # Supabase SDK 2.34.1 returns a dictionary.
            if isinstance(claims_response, dict):
                claims = claims_response.get("claims")
            else:
                # Compatibility with response objects.
                claims = getattr(claims_response, "claims", None)

            if not isinstance(claims, dict):
                raise InvalidTokenError("Invalid access token claims")
            return self._validate_claims(claims)

        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError(
                "Access token has expired"
            ) from exc

        except (InvalidTokenError, TokenExpiredError):
            raise

        except Exception:
            # Fall back only when a legacy JWT secret is configured.
            if self.settings.supabase_jwt_secret:
                return self._verify_legacy_secret(token)

            raise InvalidTokenError("Invalid access token")

    def _verify_legacy_secret(self, token: str) -> dict[str, Any]:
        try:
            claims = jwt.decode(
                token,
                self.settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience=self.settings.supabase_jwt_audience,
                issuer=f"{self.settings.supabase_url}/auth/v1",
                options={"require": ["sub", "exp", "aud", "iss"]},
            )
            return self._validate_claims(claims)

        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError(
                "Access token has expired"
            ) from exc

        except (jwt.InvalidTokenError, TypeError, ValueError) as exc:
            raise InvalidTokenError("Invalid access token") from exc

    def _validate_claims(self, claims: dict[str, Any]) -> dict[str, Any]:
        try:
            UUID(str(claims["sub"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidTokenError("Invalid access token") from exc

        if claims.get("iss") != f"{self.settings.supabase_url}/auth/v1":
            raise InvalidTokenError("Invalid access token")

        audience = claims.get("aud")
        if isinstance(audience, str):
            audiences = {audience}
        elif isinstance(audience, list) and all(
            isinstance(value, str) for value in audience
        ):
            audiences = set(audience)
        else:
            raise InvalidTokenError("Invalid access token")
        if self.settings.supabase_jwt_audience not in audiences:
            raise InvalidTokenError("Invalid access token")

        token_type = claims.get("type")

        if token_type is not None and token_type != "access":
            raise InvalidTokenError("Invalid access token")

        if claims.get("exp") is None:
            raise InvalidTokenError("Invalid access token")

        return claims
