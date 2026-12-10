"""Tests for centralized application settings."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from backend.config.settings import Settings, get_settings
from backend.utils.exceptions import ConfigurationError


def test_settings_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "test-anon-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("APP_NAME", "Test LeadFlow")
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("QUALIFICATION_ICP_PROFILE", "Target profile for tests")

    settings = Settings()

    assert settings.supabase_url == "https://project.supabase.co"
    assert settings.supabase_key == "test-anon-key"
    assert settings.app_name == "Test LeadFlow"
    assert settings.app_env == "testing"
    assert settings.debug is True
    assert settings.log_level == "DEBUG"
    assert settings.qualification_icp_profile == "Target profile for tests"


def test_missing_configuration_raises_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()

    with pytest.raises(ConfigurationError):
        get_settings()


def test_gemini_is_optional_for_startup() -> None:
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        GEMINI_API_KEY="",
        _env_file=None,
    )

    assert settings.gemini_api_key is None
    settings.validate_for_startup()


def test_gemini_model_defaults_to_flash_lite() -> None:
    settings = Settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_KEY="test-anon-key",
        _env_file=None,
    )

    assert settings.gemini_model == "gemini-3.5-flash-lite"


def test_qualification_thresholds_must_be_descending() -> None:
    with pytest.raises(PydanticValidationError):
        Settings(
            SUPABASE_URL="https://project.supabase.co",
            SUPABASE_KEY="test-anon-key",
            QUALIFICATION_EXCELLENT_THRESHOLD=60,
            QUALIFICATION_GOOD_THRESHOLD=60,
            _env_file=None,
        )
