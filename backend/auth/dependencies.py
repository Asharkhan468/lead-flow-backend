
"""FastAPI authentication dependencies."""

from uuid import UUID

from fastapi import Depends, Header

from backend.auth.identity import IdentityService
from backend.auth.jwt_verifier import JWTVerifier
from backend.auth.permissions import require_permission
from backend.config.settings import Settings, get_settings
from backend.database.connection import (
    get_authenticated_supabase_client,
    get_supabase_client,
)
from backend.models.auth import AuthenticatedUser
from backend.utils.exceptions import (
    AuthenticationError,
    AuthorizationError,
    InvalidTokenError,
)


def get_access_token(
    authorization: str | None = Header(default=None),
) -> str:
    if not authorization:
        raise AuthenticationError("Authentication required")

    scheme, separator, token = authorization.partition(" ")

    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError("Authentication required")

    return token.strip()


def get_current_user(
    token: str = Depends(get_access_token),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    client = get_supabase_client(settings)

    claims = JWTVerifier(settings, client).verify(token)

    if not isinstance(claims, dict):
        raise InvalidTokenError("Invalid access token claims")

    user_id = claims.get("sub")

    if not user_id:
        raise InvalidTokenError("Access token is missing user ID")

    identity = IdentityService(
        get_authenticated_supabase_client(settings, token)
    )

    return identity.for_user(token, UUID(str(user_id)))


def require_role_permission(permission: str):
    def dependency(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        try:
            require_permission(current_user.role, permission)
        except AuthorizationError:
            raise

        return current_user

    return Depends(dependency)
