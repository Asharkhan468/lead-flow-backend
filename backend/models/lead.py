"""Lead Pydantic models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.models.icp_evidence import ICPEvidence


class QualificationStatus(str, Enum):
    PENDING = "pending"
    QUALIFIED = "qualified"
    NEEDS_REVIEW = "needs_review"
    DISQUALIFIED = "disqualified"


class LeadPriority(str, Enum):
    UNCLASSIFIED = "unclassified"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LeadStatus(str, Enum):
    NEW = "new"
    ANALYZING = "analyzing"
    CONTACTED = "contacted"
    FOLLOW_UP = "follow_up"
    MEETING = "meeting"
    WON = "won"
    LOST = "lost"


class LeadFields(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    organization_id: UUID
    full_name: str = Field(min_length=1)
    email: EmailStr
    phone: str | None = None
    company_name: str | None = None
    website: str | None = None
    industry: str | None = None
    employee_count: int | None = Field(default=None, ge=0)
    service_required: str | None = None
    monthly_budget: Decimal | None = Field(default=None, ge=0)
    currency: str = "USD"
    requirements: str | None = None
    urgency: str | None = None
    lead_source: str | None = None
    qualification_status: QualificationStatus = QualificationStatus.PENDING
    lead_score: int = Field(default=0, ge=0, le=100)
    priority: LeadPriority = LeadPriority.UNCLASSIFIED
    status: LeadStatus = LeadStatus.NEW
    assigned_to: UUID | None = None
    contact_consent: bool = False
    icp_evidence: ICPEvidence = Field(default_factory=ICPEvidence)


class LeadCreate(LeadFields):
    """Lead fields accepted during creation."""


class LeadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    phone: str | None = None
    company_name: str | None = None
    website: str | None = None
    industry: str | None = None
    employee_count: int | None = Field(default=None, ge=0)
    service_required: str | None = None
    monthly_budget: Decimal | None = Field(default=None, ge=0)
    currency: str | None = None
    requirements: str | None = None
    urgency: str | None = None
    lead_source: str | None = None
    qualification_status: QualificationStatus | None = None
    lead_score: int | None = Field(default=None, ge=0, le=100)
    priority: LeadPriority | None = None
    status: LeadStatus | None = None
    assigned_to: UUID | None = None
    contact_consent: bool | None = None


class LeadResponse(LeadFields):
    id: UUID
    created_at: datetime
    updated_at: datetime
