"""API request and response schemas for lead management."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from backend.models.lead import LeadPriority, LeadStatus, QualificationStatus
from backend.models.icp_evidence import ICPEvidence


class LeadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=300)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    company_name: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=200)
    employee_count: int | None = Field(default=None, ge=0)
    service_required: str | None = None
    monthly_budget: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    requirements: str | None = None
    urgency: str | None = None
    lead_source: str | None = Field(default=None, max_length=100)
    status: LeadStatus = LeadStatus.NEW
    assigned_to: UUID | None = None
    contact_consent: bool = False

    @field_validator("full_name", "company_name", "industry", "service_required", "requirements", "urgency", "lead_source")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("phone must contain 7 to 15 digits")
        return value.strip()

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not value.startswith(("http://", "https://")):
            raise ValueError("website must start with http:// or https://")
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()


class LeadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=300)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    company_name: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=200)
    employee_count: int | None = Field(default=None, ge=0)
    service_required: str | None = None
    monthly_budget: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    requirements: str | None = None
    urgency: str | None = None
    lead_source: str | None = Field(default=None, max_length=100)
    status: LeadStatus | None = None
    assigned_to: UUID | None = None
    contact_consent: bool | None = None

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("full_name cannot be empty")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("phone must contain 7 to 15 digits")
        return value.strip()

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not value.startswith(("http://", "https://")):
            raise ValueError("website must start with http:// or https://")
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.strip().upper() if value is not None else None


class LeadResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: UUID
    organization_id: UUID
    full_name: str
    email: EmailStr
    phone: str | None = None
    company_name: str | None = None
    website: str | None = None
    industry: str | None = None
    employee_count: int | None = None
    service_required: str | None = None
    monthly_budget: Decimal | None = None
    currency: str = "USD"
    requirements: str | None = None
    urgency: str | None = None
    lead_source: str | None = None
    qualification_status: QualificationStatus = QualificationStatus.PENDING
    lead_score: int = 0
    priority: LeadPriority = LeadPriority.UNCLASSIFIED
    status: LeadStatus = LeadStatus.NEW
    assigned_to: UUID | None = None
    contact_consent: bool = False
    icp_evidence: ICPEvidence = Field(default_factory=ICPEvidence)
    created_at: datetime
    updated_at: datetime


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class LeadListResponse(BaseModel):
    success: bool = True
    data: list[LeadResponse]
    pagination: Pagination


class LeadDuplicateCheckResponse(BaseModel):
    is_duplicate: bool
    matches: list[LeadResponse] = Field(default_factory=list)


class LeadFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort_by: str = "created_at"
    sort_order: str = "desc"
    search: str | None = None
    status: LeadStatus | None = None
    industry: str | None = None
    source: str | None = None
    company_name: str | None = None
    priority: LeadPriority | None = None
    assigned_to: UUID | None = None
    created_from: date | None = None
    created_to: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "LeadFilter":
        if self.created_from and self.created_to and self.created_from > self.created_to:
            raise ValueError("created_from cannot be after created_to")
        return self
