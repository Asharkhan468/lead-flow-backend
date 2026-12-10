"""Versioned authentication API routes."""

from fastapi import APIRouter, Depends, Header, status

from backend.auth.password_policy import validate_password
from backend.auth.service import AuthService
from backend.auth.dependencies import get_current_user
from backend.config.settings import Settings, get_settings
from backend.database.connection import get_supabase_client
from backend.models.auth import (
    AuthTokenResponse,
    AuthenticatedUser,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegistrationResponse,
)
from backend.utils.exceptions import AuthenticationError


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


def get_auth_service(settings: Settings = Depends(get_settings)) -> AuthService:
    return AuthService(settings, get_supabase_client(settings))


@router.post("/register", response_model=AuthTokenResponse | RegistrationResponse)
def register(
    request: RegisterRequest,
    settings: Settings = Depends(get_settings),
    service: AuthService = Depends(get_auth_service),
):
    validate_password(request.password, settings.auth_password_min_length)
    return service.register(request)


@router.post("/login", response_model=AuthTokenResponse)
def login(request: LoginRequest, service: AuthService = Depends(get_auth_service)):
    return service.login(request)


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    authorization: str | None = Header(default=None),
    service: AuthService = Depends(get_auth_service),
):
    if not authorization:
        raise AuthenticationError("Authentication required")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError("Authentication required")
    service.logout(token.strip())
    return {"message": "Logout completed"}


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh(request: RefreshRequest, service: AuthService = Depends(get_auth_service)):
    return service.refresh(request.refresh_token)


@router.get("/me")
def me(current_user: AuthenticatedUser = Depends(get_current_user)):
    return current_user
