"""Lead score Pydantic models."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.models.lead import LeadPriority
from backend.models.icp_evidence import EvidenceSource


class EvidenceStatus(str, Enum):
    MATCHED = "matched"
    MISMATCHED = "mismatched"
    UNKNOWN = "unknown"


class FitClassification(str, Enum):
    EXCELLENT = "excellent"
    GOOD = "good"
    MODERATE = "moderate"
    POOR = "poor"
    INSUFFICIENT_DATA = "insufficient_data"


class CriterionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points_possible: int = Field(ge=0, le=100)
    points_awarded: int = Field(ge=0, le=100)
    status: EvidenceStatus
    evidence: str | None = None
    source_field: EvidenceSource | None = None


class ICPScoreResult(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    total_score: int = Field(ge=0, le=100)
    fit_classification: FitClassification
    priority: LeadPriority
    is_complete: bool
    criteria_breakdown: dict[str, CriterionScore]
    scoring_version: str = "icp-v1"


class LeadScoreCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    lead_id: UUID
    total_score: int | None = Field(default=None, ge=0, le=100)
    priority: LeadPriority | None = None
    criteria_breakdown: dict[str, Any] = Field(default_factory=dict)
    scoring_version: str | None = None
    is_complete: bool = False


class LeadScore(LeadScoreCreate):
    id: UUID
    created_at: datetime
    fit_classification: FitClassification | None = None

    @model_validator(mode="before")
    @classmethod
    def restore_score_metadata(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        payload = dict(value)
        payload.pop("analysis_id", None)
        payload.pop("score_fingerprint", None)
        if payload.get("fit_classification") is None:
            breakdown = payload.get("criteria_breakdown")
            metadata = breakdown.get("_score_metadata") if isinstance(breakdown, dict) else None
            if isinstance(metadata, dict):
                payload["fit_classification"] = metadata.get("fit_classification")
        return payload
