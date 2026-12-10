"""Safe, centralized exception hierarchy for LeadFlow AI."""


class LeadFlowError(Exception):
    """Base exception for expected LeadFlow application failures."""

    def __init__(self, message: str = "An application error occurred") -> None:
        super().__init__(message)


class ConfigurationError(LeadFlowError):
    """Raised when application configuration is missing or invalid."""


class DatabaseConnectionError(LeadFlowError):
    """Raised when a database client cannot be initialized."""


class DatabaseOperationError(LeadFlowError):
    """Raised when a database operation fails."""


class ExternalServiceError(LeadFlowError):
    """Raised when an external service is unavailable or rejects a request."""


class AIProviderRateLimitError(ExternalServiceError):
    """Raised when the AI provider rate-limits an analysis request."""


class AIProviderTimeoutError(ExternalServiceError):
    """Raised when the AI provider does not respond before the request timeout."""


class ValidationError(LeadFlowError):
    """Raised for invalid application or domain input."""


class AuthenticationError(LeadFlowError):
    """Raised when authentication fails or credentials are absent."""


class AuthorizationError(LeadFlowError):
    """Raised when an authenticated principal lacks required permissions."""


class InvalidTokenError(AuthenticationError):
    """Raised when an access token is malformed or invalid."""


class TokenExpiredError(AuthenticationError):
    """Raised when an access token has expired."""


class AccountDisabledError(AuthenticationError):
    """Raised when an otherwise authenticated account is disabled."""


class OrganizationAccessError(AuthorizationError):
    """Raised when an operation crosses or lacks a tenant boundary."""


class ResourceNotFoundError(LeadFlowError):
    """Raised when a requested resource cannot be found."""


class ConflictError(LeadFlowError):
    """Raised when a valid operation conflicts with existing state."""


class DuplicateLeadError(ConflictError):
    """Raised when a confirmed organization-scoped lead duplicate exists."""
