"""Notification Pydantic models."""

from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class NotificationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    user_id: UUID
    notification_type: str | None = None
    title: str = Field(min_length=1)
    message: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    is_read: bool = False


class NotificationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_read: bool
    read_at: datetime | None = None


class Notification(NotificationCreate):
    id: UUID
    read_at: datetime | None = None
    created_at: datetime
