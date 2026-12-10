"""Request-independent contracts for ICP and AI qualification endpoints."""

from datetime import datetime
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.models.analysis import LeadAnalysis
from backend.models.scoring import LeadScore


class BuyingIntent(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class GeminiAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qualification: Literal["qualified", "needs_review", "disqualified"]
    buying_intent: BuyingIntent
    recommended_priority: Literal["low", "medium", "high"] | None
    summary: str = Field(min_length=10, max_length=2000)
    extracted_requirements: list[str] = Field(max_length=30)
    identified_problems: list[str] = Field(max_length=30)
    workflow_gaps: list[str] = Field(max_length=30)
    missing_information: list[str] = Field(max_length=30)
    suggested_next_action: str = Field(min_length=1, max_length=500)
    confidence: float = Field(ge=0, le=1)


class QualificationHistoryResponse(BaseModel):
    lead_id: UUID
    scores: list[LeadScore]
    analyses: list[LeadAnalysis]


class QualificationAnalysisResponse(BaseModel):
    analysis: LeadAnalysis
    score: LeadScore


class QualificationScoreResponse(BaseModel):
    lead_id: UUID
    score: LeadScore
    scored_at: datetime
