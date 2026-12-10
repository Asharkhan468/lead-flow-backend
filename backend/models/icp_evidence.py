"""Structured, evidence-backed fields used by deterministic ICP scoring."""

from enum import Enum
from typing import Annotated, Any, Generic, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)


EvidenceValue = TypeVar("EvidenceValue")


class EvidenceSource(str, Enum):
    REQUIREMENTS = "requirements"
    SERVICE_REQUIRED = "service_required"
    INDUSTRY = "industry"
    COMPANY_NAME = "company_name"
    WEBSITE = "website"
    EMPLOYEE_COUNT = "employee_count"
    MONTHLY_BUDGET = "monthly_budget"
    PHONE = "phone"
    EMAIL = "email"
    ICP_EVIDENCE = "icp_evidence"


class EvidenceFact(BaseModel, Generic[EvidenceValue]):
    model_config = ConfigDict(extra="forbid")

    value: EvidenceValue | None = None
    evidence: str | None = Field(default=None, max_length=500)
    source_field: EvidenceSource | None = None

    @field_validator("evidence")
    @classmethod
    def normalize_evidence(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("value")
    @classmethod
    def normalize_list_values(cls, value: Any) -> Any:
        if isinstance(value, list):
            normalized = [
                item.strip() if isinstance(item, str) else item
                for item in value
            ]
            if any(not item for item in normalized):
                raise ValueError("list evidence values cannot contain blank items")
            return list(dict.fromkeys(normalized))
        return value

    @model_validator(mode="after")
    def require_evidence_for_asserted_value(self) -> "EvidenceFact[EvidenceValue]":
        if self.value is not None and not self.evidence:
            raise ValueError("evidence is required when a value is provided")
        return self


class ICPEvidence(BaseModel):
    """Explicit, attributable evidence used only by the deterministic scorer."""

    model_config = ConfigDict(extra="forbid")

    service_fit: EvidenceFact[bool] = Field(default_factory=EvidenceFact[bool])
    industry_fit: EvidenceFact[bool] = Field(default_factory=EvidenceFact[bool])
    active_campaign_count: EvidenceFact[
        Annotated[StrictInt, Field(ge=0, le=1000000)]
    ] = Field(
        default_factory=EvidenceFact[Annotated[StrictInt, Field(ge=0, le=1000000)]]
    )
    website_lead_capture: EvidenceFact[bool] = Field(default_factory=EvidenceFact[bool])
    decision_maker_involved: EvidenceFact[bool] = Field(default_factory=EvidenceFact[bool])
    verified_tools: EvidenceFact[
        Annotated[list[str], Field(max_length=25)]
    ] = Field(
        default_factory=EvidenceFact[Annotated[list[str], Field(max_length=25)]]
    )
    workflow_automation_gap: EvidenceFact[bool] = Field(default_factory=EvidenceFact[bool])

    @model_validator(mode="after")
    def default_explicit_evidence_source(self) -> "ICPEvidence":
        for field_name in type(self).model_fields:
            fact = getattr(self, field_name)
            if fact.value is not None and fact.source_field is None:
                fact.source_field = EvidenceSource.ICP_EVIDENCE
        return self
