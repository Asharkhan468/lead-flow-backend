"""Tests for logging setup."""

import logging

from backend.config.logging_config import configure_logging, get_logger


def test_logging_initialization() -> None:
    logger = configure_logging("INFO")

    assert logger.name == "leadflow_ai"
    assert logger.level == logging.INFO
    assert logger.handlers
    assert all(
        hasattr(handler, "_leadflow_handler")
        for handler in logger.handlers
    )


def test_duplicate_handler_prevention() -> None:
    logger = configure_logging("DEBUG")
    handler_count = len(logger.handlers)

    configure_logging("DEBUG")

    assert len(logger.handlers) == handler_count


def test_named_logger_uses_application_namespace() -> None:
    configure_logging("INFO")

    assert get_logger("database").name == "leadflow_ai.database"
    assert get_logger().name == "leadflow_ai"
