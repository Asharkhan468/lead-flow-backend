"""Lead analysis Pydantic models."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class LeadAnalysisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    lead_id: UUID
    provider: str | None = None
    model: str | None = None
    summary: str | None = None
    extracted_requirements: dict[str, Any] = Field(default_factory=dict)
    intent_indicators: dict[str, Any] = Field(default_factory=dict)
    missing_information: list[Any] = Field(default_factory=list)
    suggested_next_action: str | None = None
    confidence: Decimal | None = Field(default=None, ge=0, le=1)
    analysis_status: str | None = None
    qualification: str | None = None
    buying_intent: str | None = None
    recommended_priority: str | None = None
    identified_problems: list[Any] = Field(default_factory=list)
    workflow_gaps: list[Any] = Field(default_factory=list)
    icp_score_snapshot: dict[str, Any] | None = None
    error_code: str | None = None
    raw_result: dict[str, Any] = Field(default_factory=dict)


class LeadAnalysis(LeadAnalysisCreate):
    id: UUID
    created_at: datetime
