"""Application user Pydantic models."""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"
    SALES_REP = "sales_rep"
    # Backward compatibility for records created in Module 2.
    SALES_AGENT = "sales_agent"


class UserBase(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    organization_id: UUID
    email: EmailStr
    full_name: str | None = None
    role: UserRole = UserRole.SALES_AGENT
    is_active: bool = True


class UserCreate(UserBase):
    id: UUID


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = None
    role: UserRole | None = None
    is_active: bool | None = None


class User(UserBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
