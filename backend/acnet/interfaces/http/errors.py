"""Maps domain/provider errors to the `{"error": {"code", "message"}}` envelope."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from acnet.application.ports import InvalidCredentials, ProviderUnavailable
from acnet.domain.errors import (
    AlreadyDecided,
    Conflict,
    DomainError,
    Forbidden,
    InvalidState,
    NoAdminConfigured,
    NotFound,
    NotVerified,
    RateLimited,
    Unauthorized,
    ValidationFailed,
)


# Order matters: first isinstance match wins.
_STATUS_BY_ERROR: tuple[tuple[type[DomainError], int], ...] = (
    (Unauthorized, 401),
    (RateLimited, 429),
    (NotFound, 404),
    (NotVerified, 403),
    (Forbidden, 403),
    (AlreadyDecided, 409),
    (InvalidState, 409),
    (NoAdminConfigured, 409),
    (Conflict, 409),
    (ValidationFailed, 422),
)


def status_for(exc: DomainError) -> int:
    for error_type, status in _STATUS_BY_ERROR:
        if isinstance(exc, error_type):
            return status
    return 422


def _envelope(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return _envelope(status_for(exc), exc.code, str(exc))

    @app.exception_handler(InvalidCredentials)
    async def _bad_credentials(request: Request, exc: InvalidCredentials) -> JSONResponse:
        return _envelope(422, "invalid_credentials", "login or password rejected")

    @app.exception_handler(ProviderUnavailable)
    async def _provider_down(request: Request, exc: ProviderUnavailable) -> JSONResponse:
        return _envelope(422, "provider_unavailable", "identity provider is unavailable")

    @app.exception_handler(RequestValidationError)
    async def _invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _envelope(422, "validation_failed", "request body or parameters are invalid")
