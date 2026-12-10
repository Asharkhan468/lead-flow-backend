"""Assignment history Pydantic models."""

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class AssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    lead_id: UUID
    assigned_to: UUID | None = None
    assigned_by: UUID | None = None
    assignment_reason: str | None = None


class Assignment(AssignmentCreate):
    id: UUID
    created_at: datetime
