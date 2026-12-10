"""Pydantic schemas for authentication and trusted identity."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from backend.models.user import UserRole


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8)
    organization_name: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("password")
    @classmethod
    def reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("password cannot be blank")
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1)


class AuthenticatedUser(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    id: UUID
    email: EmailStr
    organization_id: UUID
    role: UserRole
    is_active: bool


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    expires_at: datetime | None = None
    user: AuthenticatedUser


class CurrentUserResponse(BaseModel):
    id: UUID
    email: EmailStr
    organization_id: UUID
    role: UserRole
    is_active: bool


class RegistrationResponse(BaseModel):
    message: str
    email_verification_required: bool
