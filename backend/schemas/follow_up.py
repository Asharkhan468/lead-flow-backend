"""Request and response schemas for AI follow-up and human approval workflow."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.models.email_draft import EmailDraft, EmailDraftStatus


class FollowUpGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tone: str | None = Field(default=None, max_length=100)
    purpose: Literal["introduction", "follow_up", "re_engagement"] = "introduction"


class FollowUpGenerateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: EmailDraft
    simulated: bool = False


class FollowUpListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drafts: list[EmailDraft]
    total: int


class FollowUpEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1, max_length=10000)
    tone: str | None = Field(default=None, max_length=100)
    recipient: EmailStr | None = None


class FollowUpApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FollowUpRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class FollowUpSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    simulated: bool = False


class FollowUpSendResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: UUID
    status: EmailDraftStatus
    sent_at: datetime | None = None
    provider_message_id: str | None = None
    simulated: bool
    error: str | None = None


class FollowUpScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_follow_up_date: datetime


class FollowUpStatsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_drafts: int
    pending_review: int
    approved: int
    sent: int
    simulated: int
    rejected: int
    failed: int


class GeminiEmailDraftOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=10000)
    purpose: str
    recommended_next_follow_up_days: int = Field(ge=1, le=90)
    confidence: float = Field(ge=0, le=1)
