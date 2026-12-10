"""Tests for the custom exception hierarchy."""

import pytest

from backend.utils.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    DatabaseConnectionError,
    DatabaseOperationError,
    ExternalServiceError,
    LeadFlowError,
    ResourceNotFoundError,
    ValidationError,
)


@pytest.mark.parametrize(
    "exception_type",
    [
        ConfigurationError,
        DatabaseConnectionError,
        DatabaseOperationError,
        ExternalServiceError,
        ValidationError,
        AuthenticationError,
        AuthorizationError,
        ResourceNotFoundError,
    ],
)
def test_exception_types_share_safe_base(exception_type: type[LeadFlowError]) -> None:
    error = exception_type("safe message")

    assert isinstance(error, LeadFlowError)
    assert str(error) == "safe message"
