"""Supabase Auth application service."""

from datetime import datetime, timezone
from typing import Any

from supabase import Client

from backend.config.settings import Settings
from backend.database.connection import get_authenticated_supabase_client
from backend.models.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    RegistrationResponse,
)
from backend.models.user import UserRole
from backend.utils.exceptions import AuthenticationError, ExternalServiceError


def _safe_auth_response(response: Any) -> tuple[Any, dict[str, Any] | None]:
    session = getattr(response, "session", None)
    user = getattr(response, "user", None)
    if session is None:
        return user, None
    return user, session


class AuthService:
    def __init__(self, settings: Settings, client: Client) -> None:
        self.settings = settings
        self.client = client

    def register(self, request: RegisterRequest) -> AuthTokenResponse | RegistrationResponse:
        try:
            response = self.client.auth.sign_up({
                "email": str(request.email),
                "password": request.password,
                "options": {
                    "data": {
                        "organization_name": request.organization_name or "Personal Organization",
                    }
                },
            })
        except Exception as exc:
            raise ExternalServiceError("Registration could not be completed") from exc

        user = getattr(response, "user", None)
        if user is None:
            raise AuthenticationError("Registration could not be completed")

        user_id = getattr(user, "id", None)
        if not user_id:
            raise AuthenticationError("Registration could not be completed")

        session = getattr(response, "session", None)
        if session is None:
            # Email verification or configured signup behavior may leave no session.
            return RegistrationResponse(
                message="Registration submitted. Verify your email before signing in.",
                email_verification_required=True,
            )

        return self._token_response(session, str(request.email), user_id)

    def login(self, request: LoginRequest) -> AuthTokenResponse:
        try:
            response = self.client.auth.sign_in_with_password({
                "email": str(request.email),
                "password": request.password,
            })
        except Exception as exc:
            raise AuthenticationError("Invalid email or password") from exc

        session = getattr(response, "session", None)
        if session is None:
            raise AuthenticationError("Invalid email or password")
        user = getattr(response, "user", None)
        if user is None:
            raise AuthenticationError("Invalid email or password")
        return self._token_response(
            session,
            getattr(user, "email", str(request.email)),
            getattr(user, "id", None),
        )

    def refresh(self, refresh_token: str) -> AuthTokenResponse:
        try:
            response = self.client.auth.refresh_session(refresh_token)
        except Exception as exc:
            raise AuthenticationError("Refresh session is invalid or expired") from exc
        session = getattr(response, "session", None)
        user = getattr(response, "user", None)
        if session is None or user is None:
            raise AuthenticationError("Refresh session is invalid or expired")
        return self._token_response(
            session,
            getattr(user, "email", ""),
            getattr(user, "id", None),
        )

    def logout(self, access_token: str) -> None:
        try:
            self.client.auth.set_session(access_token, "")
            self.client.auth.sign_out()
        except Exception as exc:
            raise AuthenticationError("Logout could not be completed") from exc

    def _token_response(
        self,
        session: Any,
        email: str,
        user_id: str | None,
    ) -> AuthTokenResponse:
        if not user_id:
            raise AuthenticationError("Authentication response is incomplete")
        expires_at = getattr(session, "expires_at", None)
        if isinstance(expires_at, (int, float)):
            expires_at_value = datetime.fromtimestamp(expires_at, tz=timezone.utc)
        else:
            expires_at_value = None

        # Public profile resolution is performed by /me and the auth dependency.
        from backend.auth.identity import IdentityService
        access_token = str(session.access_token)
        identity = IdentityService(
            get_authenticated_supabase_client(self.settings, access_token)
        )
        trusted = identity.for_user(access_token, user_id)
        return AuthTokenResponse(
            access_token=str(session.access_token),
            refresh_token=getattr(session, "refresh_token", None),
            token_type=getattr(session, "token_type", "bearer") or "bearer",
            expires_in=getattr(session, "expires_in", None),
            expires_at=expires_at_value,
            user=trusted,
        )
