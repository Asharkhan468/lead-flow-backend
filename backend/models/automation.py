"""Automation rule Pydantic models."""

from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class AutomationRuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    name: str = Field(min_length=1)
    description: str | None = None
    trigger_type: str | None = None
    conditions: dict[str, Any] = Field(default_factory=dict)
    actions: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = False
    created_by: UUID | None = None


class AutomationRuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None
    trigger_type: str | None = None
    conditions: dict[str, Any] | None = None
    actions: dict[str, Any] | None = None
    is_enabled: bool | None = None


class AutomationRule(AutomationRuleCreate):
    id: UUID
    created_at: datetime
    updated_at: datetime
