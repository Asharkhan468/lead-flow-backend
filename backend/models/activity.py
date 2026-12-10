"""Immutable activity timeline Pydantic models."""

from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class ActivityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    lead_id: UUID
    actor_id: UUID | None = None
    event_type: str = Field(min_length=1)
    description: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class Activity(ActivityCreate):
    id: UUID
    created_at: datetime
