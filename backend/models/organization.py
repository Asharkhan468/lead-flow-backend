"""Organization Pydantic models."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OrganizationBase(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    name: str = Field(min_length=1)
    slug: str | None = Field(default=None, min_length=1)
    industry: str | None = None
    website: str | None = None
    company_size: str | None = None
    subscription_plan: str = "free"
    is_active: bool = True
    settings: dict[str, Any] = Field(default_factory=dict)


class OrganizationCreate(OrganizationBase):
    """Fields accepted when creating an organization."""


class OrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    slug: str | None = Field(default=None, min_length=1)
    industry: str | None = None
    website: str | None = None
    company_size: str | None = None
    subscription_plan: str | None = None
    is_active: bool | None = None
    settings: dict[str, Any] | None = None


class Organization(OrganizationBase):
    """Organization database response model."""

    id: UUID
    created_at: datetime
    updated_at: datetime
