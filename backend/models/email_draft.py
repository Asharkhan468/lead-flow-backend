"""Email draft Pydantic models for follow-up and human approval workflow."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class EmailDraftStatus(str, Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    MANUALLY_SENT = "manually_sent"
    SENT = "sent"
    SIMULATED = "simulated"
    FAILED = "failed"


class EmailDraftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    organization_id: UUID
    lead_id: UUID
    recipient: EmailStr
    subject: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1, max_length=10000)
    tone: str | None = Field(default=None, max_length=100)
    status: EmailDraftStatus = EmailDraftStatus.DRAFT
    created_by: UUID | None = None
    next_follow_up_date: datetime | None = None


class EmailDraftUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1, max_length=10000)
    tone: str | None = Field(default=None, max_length=100)
    status: EmailDraftStatus | None = None
    recipient: EmailStr | None = None
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    next_follow_up_date: datetime | None = None


class EmailDraft(EmailDraftCreate):
    id: UUID
    recipient: EmailStr
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    sent_at: datetime | None = None
    provider_message_id: str | None = None
    error_details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
