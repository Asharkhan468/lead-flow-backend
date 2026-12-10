"""Centralized logging configuration."""

import logging
import sys
from typing import Iterable

from backend.config.settings import get_settings


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
SENSITIVE_LABELS = ("api_key", "password", "token", "secret", "authorization")


def configure_logging(level: str | None = None) -> logging.Logger:
    """Configure one console handler and return the application logger."""
    if level is None:
        level = get_settings().log_level

    normalized = level.upper()
    if normalized not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ValueError("Unsupported log level")

    root_logger = logging.getLogger()
    root_logger.setLevel(normalized)

    leadflow_logger = logging.getLogger("leadflow_ai")
    leadflow_logger.setLevel(normalized)
    leadflow_logger.propagate = False

    if not any(
        getattr(handler, "_leadflow_handler", False)
        for handler in leadflow_logger.handlers
    ):
        handler = logging.StreamHandler(sys.stdout)
        handler.set_name("leadflow-console")
        setattr(handler, "_leadflow_handler", True)
        handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
        leadflow_logger.addHandler(handler)

    return leadflow_logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a named reusable logger under the LeadFlow logging namespace."""
    if not name:
        return logging.getLogger("leadflow_ai")
    if name == "leadflow_ai" or name.startswith("leadflow_ai."):
        return logging.getLogger(name)
    return logging.getLogger(f"leadflow_ai.{name}")


def redact_sensitive_fields(values: Iterable[str]) -> list[str]:
    """Return values with labels that indicate secrets redacted."""
    return [
        "<redacted>"
        if any(label in value.lower() for label in SENSITIVE_LABELS)
        else value
        for value in values
    ]
