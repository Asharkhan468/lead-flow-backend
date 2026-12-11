"""LeadFlow AI backend application entry point."""

import logging
import re
import traceback
from typing import Any

from backend.config.logging_config import configure_logging
from backend.config.settings import Settings, get_settings
from backend.database.connection import get_supabase_client
from backend.utils.exceptions import LeadFlowError

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from backend.api.auth_routes import router as auth_router
from backend.utils.exceptions import (
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AccountDisabledError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DatabaseConnectionError,
    DatabaseOperationError,
    ExternalServiceError,
    InvalidTokenError,
    ResourceNotFoundError,
    TokenExpiredError,
    ValidationError,
)
from backend.config.logging_config import get_logger


logger = get_logger("api")


def _sanitize_database_diagnostic(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value
    elif isinstance(value, (int, float, bool)):
        text = str(value)
    else:
        return f"<{type(value).__name__}>"

    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [redacted]", text)
    text = re.sub(
        r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b",
        "[redacted-token]",
        text,
    )
    text = re.sub(
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[redacted-email]",
        text,
    )
    text = re.sub(
        r"(?i)\b(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|"
        r"password|secret|authorization)\b\s*([:=])\s*[^\s,;]+",
        r"\1\2[redacted]",
        text,
    )
    text = re.sub(
        r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)",
        "[redacted-number]",
        text,
    )
    text = re.sub(
        r"(https?://)[^/@\s]+:[^/@\s]+@",
        r"\1[redacted]@",
        text,
    )
    return text[:500]


def _log_application_failure(exc: BaseException) -> None:
    """Log exception types, database codes, and stack frames without values."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None:
        chain.append(current)
        current = current.__cause__ or current.__context__

    error_types = "->".join(type(error).__name__ for error in chain)
    error_codes = []
    database_error_messages = []
    postgrest_diagnostics = []
    stack_frames = []
    for error in chain:
        code = getattr(error, "code", None)
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code):
            error_codes.append(code)
        if isinstance(code, str) and (
            code.startswith("PGRST") or code == "42703"
        ):
            for field in ("message", "details", "hint"):
                diagnostic = _sanitize_database_diagnostic(
                    getattr(error, field, None)
                )
                if diagnostic:
                    postgrest_diagnostics.append(f"{field}={diagnostic}")
        message = getattr(error, "message", None)
        if code == "42501" and isinstance(message, str):
            safe_message = message.strip()
            if re.fullmatch(
                r"(?:permission denied for (?:table|relation|function|schema) "
                r"[A-Za-z0-9_.\"]{1,100}|new row violates row-level security "
                r"policy for table [A-Za-z0-9_.\"]{1,100})",
                safe_message,
            ):
                database_error_messages.append(safe_message)
        if error.__traceback__ is not None:
            stack_frames.extend(traceback.format_tb(error.__traceback__))

    logger.error(
        "application_request_failed exception_chain=%s database_error_codes=%s "
        "database_error_messages=%s postgrest_diagnostics=%s stack_trace=%s",
        error_types,
        ",".join(error_codes) or "none",
        " | ".join(database_error_messages) or "none",
        " | ".join(postgrest_diagnostics) or "none",
        "".join(stack_frames).strip() or "unavailable",
    )


def _log_external_service_failure(exc: ExternalServiceError) -> None:
    """Log the exception chain without exposing configured credentials."""
    secret = get_settings().gemini_api_key
    chain: list[str] = []
    current: BaseException | None = exc
    while current is not None:
        message = _sanitize_database_diagnostic(str(current)) or ""
        if secret:
            message = message.replace(secret, "[redacted]")
        chain.append(f"{type(current).__name__}: {message}")
        current = current.__cause__ or current.__context__

    safe_exception = RuntimeError(" | ".join(chain))
    safe_exception.__traceback__ = exc.__traceback__
    try:
        raise safe_exception from None
    except RuntimeError:
        logger.exception("external_service_unavailable")


def create_app() -> FastAPI:
    app = FastAPI(title="LeadFlow AI", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "https://lead-flow-frontend-zeta.vercel.app",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router)
    from backend.api.leads_routes import router as leads_router
    from backend.api.qualification_routes import router as qualification_router
    from backend.api.follow_up_routes import router as follow_up_router
    app.include_router(leads_router)
    app.include_router(qualification_router)
    app.include_router(follow_up_router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        """Report process liveness without exposing dependency diagnostics."""
        return {"status": "ok"}

    @app.exception_handler(AuthenticationError)
    async def authentication_error_handler(
        _request: Request,
        exc: AuthenticationError,
    ) -> JSONResponse:
        status_code = 403 if isinstance(exc, AccountDisabledError) else 401
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    @app.exception_handler(AuthorizationError)
    async def authorization_error_handler(
        _request: Request,
        exc: AuthorizationError,
    ) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.exception_handler(ValidationError)
    async def validation_error_handler(
        _request: Request,
        exc: ValidationError,
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ResourceNotFoundError)
    async def resource_not_found_handler(
        _request: Request,
        exc: ResourceNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def conflict_handler(
        _request: Request,
        exc: ConflictError,
    ) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(AIProviderRateLimitError)
    async def ai_rate_limit_handler(
        _request: Request,
        _exc: AIProviderRateLimitError,
    ) -> JSONResponse:
        logger.warning("ai_provider_rate_limited")
        return JSONResponse(
            status_code=429,
            content={"detail": "AI analysis is temporarily rate-limited"},
        )

    @app.exception_handler(AIProviderTimeoutError)
    async def ai_timeout_handler(
        _request: Request,
        _exc: AIProviderTimeoutError,
    ) -> JSONResponse:
        logger.warning("ai_provider_timeout")
        return JSONResponse(
            status_code=504,
            content={"detail": "AI analysis timed out"},
        )

    @app.exception_handler(ExternalServiceError)
    async def external_service_error_handler(
        _request: Request,
        exc: ExternalServiceError,
    ) -> JSONResponse:
        _log_external_service_failure(exc)
        return JSONResponse(
            status_code=503,
            content={"detail": "AI analysis service is unavailable"},
        )

    @app.exception_handler(DatabaseOperationError)
    async def database_operation_error_handler(
        _request: Request,
        exc: DatabaseOperationError,
    ) -> JSONResponse:
        _log_application_failure(exc)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "The data service is unavailable. Please try again."
            },
        )

    @app.exception_handler(LeadFlowError)
    async def database_error_handler(
        _request: Request,
        exc: LeadFlowError,
    ) -> JSONResponse:
        _log_application_failure(exc)
        return JSONResponse(status_code=500, content={"detail": "An internal service error occurred"})

    @app.exception_handler(Exception)
    async def unexpected_error_handler(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        _log_application_failure(exc)
        return JSONResponse(status_code=500, content={"detail": "An internal service error occurred"})

    return app


def initialize_application(
    settings: Settings | None = None,
    *,
    connect_database: bool = False,
) -> tuple[Settings, logging.Logger]:
    """Initialize configuration and logging, optionally creating the DB client."""
    active_settings = settings or get_settings()
    active_settings.validate_for_startup()
    logger = configure_logging(active_settings.log_level)

    logger.info("Starting %s in %s environment", active_settings.app_name, active_settings.app_env)

    if connect_database:
        try:
            get_supabase_client(active_settings)
            logger.info("Supabase client initialized")
        except LeadFlowError as exc:
            logger.error("Startup failure: %s", exc)
            raise

    return active_settings, logger


def health_check(
    settings: Settings | None = None,
    *,
    check_database: bool = False,
) -> dict[str, Any]:
    """Return non-secret application health information."""
    active_settings = settings or get_settings()
    result: dict[str, Any] = {
        "status": "healthy",
        "app_name": active_settings.app_name,
        "environment": active_settings.app_env,
        "database": "not_checked",
    }

    if check_database:
        client = get_supabase_client(active_settings)
        result["database"] = "initialized" if client is not None else "unavailable"

    return result


def run_application() -> dict[str, Any]:
    """Run the local application startup sequence."""
    settings, logger = initialize_application(connect_database=True)
    health = health_check(settings, check_database=True)
    logger.info("Application ready")
    return health
