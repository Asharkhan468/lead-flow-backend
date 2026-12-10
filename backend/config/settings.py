
"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import (
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.utils.exceptions import ConfigurationError


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    supabase_url: str = Field(validation_alias="SUPABASE_URL")
    supabase_key: str = Field(validation_alias="SUPABASE_KEY")

    gemini_api_key: str | None = Field(
        default=None,
        validation_alias="GEMINI_API_KEY",
    )

    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        validation_alias="GEMINI_MODEL",
        min_length=1,
        max_length=100,
    )

    gemini_fallback_model: str | None = Field(
        default=None,
        validation_alias="GEMINI_FALLBACK_MODEL",
        max_length=100,
    )

    gemini_timeout_ms: int = Field(
        default=30000,
        validation_alias="GEMINI_TIMEOUT_MS",
        ge=1000,
        le=120000,
    )

    qualification_excellent_threshold: int = Field(
        default=80,
        validation_alias="QUALIFICATION_EXCELLENT_THRESHOLD",
        ge=0,
        le=100,
    )

    qualification_good_threshold: int = Field(
        default=60,
        validation_alias="QUALIFICATION_GOOD_THRESHOLD",
        ge=0,
        le=100,
    )

    qualification_moderate_threshold: int = Field(
        default=40,
        validation_alias="QUALIFICATION_MODERATE_THRESHOLD",
        ge=0,
        le=100,
    )

    qualification_icp_profile: str = Field(
        default=(
            "Target services: US-based digital marketing agencies, performance "
            "marketing agencies, paid advertising agencies, lead-generation "
            "agencies, and growth marketing agencies. Relevant services include "
            "digital marketing, Google Ads/PPC, Meta Ads, SEO/SEM, lead "
            "generation, campaign management, conversion rate optimization, "
            "marketing automation, and CRM management/integration. "
            "Target industries: digital marketing, advertising and marketing "
            "services, performance marketing, lead generation, growth marketing, "
            "search engine marketing, social media marketing, MarTech, demand "
            "generation, and marketing consulting. Prioritize US-based B2B "
            "agencies serving multiple business clients, generating inbound "
            "leads, managing recurring campaigns, and routing leads through "
            "sales teams. Approximately 5-30 employees is a preference, not "
            "proof of industry or service fit. Do not classify unrelated "
            "businesses as industry-fit merely because they use marketing tools."
        ),
        validation_alias="QUALIFICATION_ICP_PROFILE",
        min_length=1,
        max_length=4000,
    )

    app_name: str = Field(
        default="LeadFlow AI",
        validation_alias="APP_NAME",
    )

    app_env: str = Field(
        default="development",
        validation_alias="APP_ENV",
    )

    debug: bool = Field(
        default=False,
        validation_alias="DEBUG",
    )

    log_level: str = Field(
        default="INFO",
        validation_alias="LOG_LEVEL",
    )

    supabase_jwt_secret: str | None = Field(
        default=None,
        validation_alias="SUPABASE_JWT_SECRET",
    )

    supabase_jwt_audience: str = Field(
        default="authenticated",
        validation_alias="SUPABASE_JWT_AUDIENCE",
    )

    auth_password_min_length: int = Field(
        default=12,
        ge=8,
        validation_alias="AUTH_PASSWORD_MIN_LENGTH",
    )

    supabase_service_role_key: str | None = Field(
        default=None,
        validation_alias="SUPABASE_SERVICE_ROLE_KEY",
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize and validate the configured logging level."""
        normalized = value.upper()

        if normalized not in {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        }:
            raise ValueError(
                "LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL"
            )

        return normalized

    @field_validator("supabase_url", "supabase_key")
    @classmethod
    def validate_required_secret(cls, value: str) -> str:
        """Reject blank credentials and common placeholder values."""
        cleaned = value.strip()

        if not cleaned:
            raise ValueError("credential cannot be blank")

        if cleaned.lower().startswith("your_") or cleaned.lower() in {
            "changeme",
            "example",
            "placeholder",
        }:
            raise ValueError("credential uses a placeholder value")

        return cleaned

    @field_validator("gemini_api_key")
    @classmethod
    def normalize_optional_gemini_key(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned = value.strip()

        if not cleaned or cleaned.lower().startswith("your_") or cleaned.lower() in {
            "changeme",
            "example",
            "placeholder",
        }:
            return None

        return cleaned

    @field_validator("gemini_model")
    @classmethod
    def normalize_gemini_model(cls, value: str) -> str:
        cleaned = value.strip()

        if not cleaned:
            raise ValueError("GEMINI_MODEL cannot be blank")

        return cleaned

    @field_validator("gemini_fallback_model")
    @classmethod
    def normalize_fallback_model(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned = value.strip()

        return cleaned or None

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        """Require an absolute Supabase project URL."""
        if not value.startswith(("http://", "https://")):
            raise ValueError(
                "SUPABASE_URL must be an absolute HTTP(S) URL"
            )

        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_qualification_thresholds(self) -> "Settings":
        if not (
            self.qualification_excellent_threshold
            > self.qualification_good_threshold
            > self.qualification_moderate_threshold
        ):
            raise ValueError(
                "Qualification thresholds must be strictly descending"
            )

        return self

    def validate_for_startup(self) -> None:
        """Validate settings that are required by application startup."""
        if not self.supabase_url or not self.supabase_key:
            raise ConfigurationError(
                "Supabase configuration is incomplete"
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached, centralized application settings instance."""
    try:
        return Settings()

    except ValidationError as exc:
        missing = [
            error["loc"][0]
            for error in exc.errors(include_url=False)
            if error["type"] in {"missing", "value_error"}
        ]

        raise ConfigurationError(
            "Required application configuration is missing or invalid"
        ) from exc
