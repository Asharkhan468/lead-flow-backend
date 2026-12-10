"""Grounded Gemini evidence extraction and analysis without score calculation."""

import json
import re
import time
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError as PydanticValidationError

from backend.config.settings import Settings
from backend.models.icp_evidence import ICPEvidence
from backend.models.scoring import ICPScoreResult
from backend.schemas.qualification import GeminiAnalysisOutput
from backend.utils.exceptions import (
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    ExternalServiceError,
)


_EMAIL_PATTERN = re.compile(
    r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
)

_PHONE_PATTERN = re.compile(
    r"(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)"
)

_CAMPAIGN_COUNT_PATTERN = re.compile(
    r"\b(no|zero|one|two|three|four|five|six|seven|eight|nine|ten|\d+)"
    r"\s+(?:(?:active|client|advertising)\s+){0,3}campaigns?\b",
    re.IGNORECASE,
)

_CAMPAIGN_COUNT_WORDS = {
    "no": 0,
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_EVIDENCE_SOURCE_FIELDS = {
    "service_fit": {"requirements", "service_required"},
    "industry_fit": {"industry", "requirements"},
    "active_campaign_count": {"requirements"},
    "website_lead_capture": {"requirements"},
    "decision_maker_involved": {"requirements"},
    "verified_tools": {"requirements"},
    "workflow_automation_gap": {"requirements"},
}

_GEMINI_JSON_SCHEMA_KEYWORDS = {
    "$id",
    "$defs",
    "$ref",
    "$anchor",
    "type",
    "format",
    "title",
    "description",
    "enum",
    "items",
    "prefixItems",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "anyOf",
    "oneOf",
    "properties",
    "required",
    "propertyOrdering",
}

_TRANSIENT_GEMINI_ERROR_CODES = {
    408,
    500,
    502,
    503,
    504,
}

_MAX_ATTEMPTS_PER_MODEL = 3


class GeminiAnalysisService:
    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
    ) -> None:
        self.settings = settings
        self.api_key = settings.gemini_api_key
        self.model = settings.gemini_model
        self.fallback_model = settings.gemini_fallback_model
        self.timeout_ms = settings.gemini_timeout_ms
        self._client = client

    @property
    def is_configured(self) -> bool:
        return self._client is not None or bool(self.api_key)

    @staticmethod
    def _safe_text(
        value: Any,
        limit: int = 1200,
    ) -> str | None:
        if not isinstance(value, str):
            return None

        if _EMAIL_PATTERN.search(value) or _PHONE_PATTERN.search(value):
            return "[omitted: contact information detected]"

        return value[:limit]

    @staticmethod
    def _normalized_quote(value: str) -> str:
        return " ".join(value.split()).casefold()

    def _build_evidence_prompt(
        self,
        lead: dict[str, Any],
    ) -> tuple[str, dict[str, str]]:
        evidence_sources: dict[str, str] = {}

        for field_name, limit in (
            ("requirements", 1200),
            ("service_required", 300),
            ("industry", 200),
        ):
            safe_value = self._safe_text(
                lead.get(field_name),
                limit,
            )

            if safe_value and not safe_value.startswith("[omitted:"):
                evidence_sources[field_name] = safe_value

                context = {
                    **evidence_sources,
                    "company_name": self._safe_text(
                        lead.get("company_name"),
                        300,
                    ),
                    "website": self._safe_text(
                        lead.get("website"),
                        500,
                    ),
                    "employee_count": lead.get("employee_count"),
                    "monthly_budget": (
                        str(lead["monthly_budget"])
                        if lead.get("monthly_budget") is not None
                        else None
                    ),
                }

                prompt = (
                    "Extract only explicitly stated ICP facts from the supplied lead "
                    "fields. Never browse or visit the website. A company name or URL "
                    "alone must not be used as evidence. Do not infer tools, campaign "
                    "counts, website lead capture, decision-maker authority, or workflow "
                    "gaps. For service_fit, compare an explicitly requested service "
                    "with the target profile. For industry_fit, use explicit industry "
                    "or requirements text; missing location or other qualifiers must "
                    "not be invented. Return null for every unsupported fact. Set "
                    "source_field to the exact field used and evidence to an exact "
                    "quote from that field. Do not use phone or email.\n\n"
                    f"Target ICP profile:\n"
                    f"{self.settings.qualification_icp_profile}\n\n"
                    "Source fields (company_name and website are identification-only; "
                    "employee_count and monthly_budget are context, not standalone "
                    "proof of a criterion):\n"
                    f"{json.dumps(context, ensure_ascii=True)}"
                )

                return prompt, evidence_sources

    @staticmethod
    def _gemini_response_schema(
        response_model: type[BaseModel],
    ) -> dict[str, Any]:
        schema = response_model.model_json_schema()

        def remove_unsupported_keywords(value: Any) -> Any:
            if isinstance(value, dict):
                sanitized: dict[str, Any] = {}

                for key, item in value.items():
                    if key in {"$defs", "properties"} and isinstance(item, dict):
                        sanitized[key] = {
                            name: remove_unsupported_keywords(definition)
                            for name, definition in item.items()
                        }

                    elif key in _GEMINI_JSON_SCHEMA_KEYWORDS:
                        sanitized[key] = remove_unsupported_keywords(item)

                return sanitized

            if isinstance(value, list):
                return [remove_unsupported_keywords(item) for item in value]

            return value

        return remove_unsupported_keywords(schema)

    def _validate_extracted_evidence(
        self,
        evidence: ICPEvidence,
        evidence_sources: dict[str, str],
    ) -> None:
        for criterion, allowed_sources in _EVIDENCE_SOURCE_FIELDS.items():
            fact = getattr(evidence, criterion)

            if fact.value is None:
                fact.evidence = None
                fact.source_field = None
                continue

            source_field = fact.source_field
            source_name = (
                source_field.value
                if source_field is not None
                else None
            )

            source_text = evidence_sources.get(source_name or "")
            quote = fact.evidence

            if (
                source_name not in allowed_sources
                or source_text is None
                or quote is None
                or self._normalized_quote(quote)
                not in self._normalized_quote(source_text)
            ):
                raise ExternalServiceError(
                    "Gemini returned ICP evidence that cannot be verified"
                )

            if criterion == "active_campaign_count":
                cited_counts = {
                    (
                        int(match.group(1))
                        if match.group(1).isdigit()
                        else _CAMPAIGN_COUNT_WORDS[
                            match.group(1).casefold()
                        ]
                    )
                    for match in _CAMPAIGN_COUNT_PATTERN.finditer(quote)
                }

                if len(cited_counts) != 1 or fact.value not in cited_counts:
                    raise ExternalServiceError(
                        "Gemini returned an unsupported campaign count"
                    )

            if criterion == "verified_tools":
                normalized_quote = self._normalized_quote(quote)

                if any(
                    self._normalized_quote(tool) not in normalized_quote
                    for tool in fact.value
                ):
                    raise ExternalServiceError(
                        "Gemini returned an unsupported CRM or tool"
                    )


    def extract_icp_evidence(
        self,
        lead: dict[str, Any],
    ) -> ICPEvidence:
        prompt, evidence_sources = self._build_evidence_prompt(lead)

        if not evidence_sources:
            return ICPEvidence()

        text = self._generate_text(
            prompt,
            ICPEvidence,
            temperature=0,
        )

        try:
            evidence = ICPEvidence.model_validate_json(text)

        except (PydanticValidationError, ValueError) as exc:
            raise ExternalServiceError(
                "Gemini returned invalid structured ICP evidence"
            ) from exc

        self._validate_extracted_evidence(
            evidence,
            evidence_sources,
        )

        return evidence

    def _build_prompt(
        self,
        lead: dict[str, Any],
        score: ICPScoreResult,
    ) -> str:
        business_context = {
            "industry": self._safe_text(
                lead.get("industry"),
                200,
            ),
            "service_required": self._safe_text(
                lead.get("service_required"),
                300,
            ),
            "employee_count": lead.get("employee_count"),
            "monthly_budget": (
                str(lead["monthly_budget"])
                if lead.get("monthly_budget") is not None
                else None
            ),
            "currency": lead.get("currency"),
            "requirements": self._safe_text(
                lead.get("requirements")
            ),
            "urgency": self._safe_text(
                lead.get("urgency"),
                300,
            ),
            "lead_source": self._safe_text(
                lead.get("lead_source"),
                100,
            ),
        }

        score_data = score.model_dump(mode="json")

        score_context = {
            key: score_data[key]
            for key in (
                "total_score",
                "fit_classification",
                "priority",
                "is_complete",
            )
        }

        score_context["criteria_breakdown"] = {
            name: {
                "points_possible": item["points_possible"],
                "points_awarded": item["points_awarded"],
                "status": item["status"],
            }
            for name, item in score_data["criteria_breakdown"].items()
        }

        return (
            "Analyze this marketing-agency lead using only the supplied business "
            "context. Do not infer or change ICP evidence, score, or score "
            "classification. The deterministic score is authoritative. Do not "
            "infer facts from a company name, website, contact details, or "
            "missing data. Return only the required JSON schema. When information "
            "is insufficient, use needs_review, unknown buying intent, null "
            "priority, and explain what is missing.\n\n"
            f"Business context:\n"
            f"{json.dumps(business_context, ensure_ascii=True)}\n\n"
            f"Deterministic score (read-only):\n"
            f"{json.dumps(score_context, ensure_ascii=True)}"
        )

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        if not self.api_key:
            raise ExternalServiceError(
                "Gemini analysis is not configured"
            )

        self._client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                timeout=self.timeout_ms,
            ),
        )

        return self._client

    def analyze(
        self,
        lead: dict[str, Any],
        score: ICPScoreResult,
    ) -> GeminiAnalysisOutput:
        prompt = self._build_prompt(lead, score)

        text = self._generate_text(
            prompt,
            GeminiAnalysisOutput,
        )

        try:
            return GeminiAnalysisOutput.model_validate_json(text)

        except (PydanticValidationError, ValueError) as exc:
            raise ExternalServiceError(
                "Gemini returned an invalid structured analysis"
            ) from exc

    
    def _generate_text(
        self,
        prompt: str,
        response_schema: type[BaseModel],
        *,
        temperature: float = 0.1,
    ) -> str:
        client = self._get_client()

        models_to_try = [self.model]

        if self.fallback_model and self.fallback_model != self.model:
            models_to_try.append(self.fallback_model)

        last_error: Exception | None = None

        for model_name in models_to_try:
            for attempt in range(_MAX_ATTEMPTS_PER_MODEL):
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_json_schema=self._gemini_response_schema(
                                response_schema
                            ),
                            temperature=temperature,
                        ),
                    )

                    response_text = getattr(response, "text", None)

                    if not isinstance(response_text, str) or not response_text.strip():
                        raise ExternalServiceError(
                            "Gemini returned an empty response"
                        )

                    return response_text

                except genai_errors.APIError as exc:
                    error_code = getattr(exc, "code", None)

                    if error_code == 429:
                        raise AIProviderRateLimitError(
                            "Gemini analysis rate limit reached"
                        ) from exc

                    if error_code not in _TRANSIENT_GEMINI_ERROR_CODES:
                        raise ExternalServiceError(
                            "Gemini analysis request failed"
                        ) from exc

                    last_error = exc

                except (TimeoutError, httpx.TimeoutException) as exc:
                    last_error = exc

                    if attempt < _MAX_ATTEMPTS_PER_MODEL - 1:
                        time.sleep(2 ** attempt)

                        if isinstance(
                            last_error,
                            (TimeoutError, httpx.TimeoutException),
                        ) or getattr(last_error, "code", None) in {408, 504}:
                            raise AIProviderTimeoutError(
                                "Gemini analysis timed out after retries"
                            ) from last_error

                        raise ExternalServiceError(
                            "Gemini analysis failed after retries on configured models"
                        ) from last_error
