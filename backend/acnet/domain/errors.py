"""Domain errors. Each carries a stable `code` that interfaces map to HTTP/bot replies."""

from __future__ import annotations


class DomainError(Exception):
    code: str = "domain_error"

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message or self.code)
        if code is not None:
            self.code = code


class ValidationFailed(DomainError):
    code = "validation_failed"


class Unauthorized(DomainError):
    code = "unauthorized"


class NotFound(DomainError):
    code = "not_found"


class Conflict(DomainError):
    code = "conflict"


class DuplicateRecord(Conflict):
    """A unique constraint of the store rejected the write (lost a race for the same value)."""


class RateLimited(DomainError):
    code = "rate_limited"


class Forbidden(DomainError):
    code = "forbidden"


class InvalidState(DomainError):
    code = "invalid_state"


class AlreadyDecided(InvalidState):
    """A moderation decision was already recorded (first admin/owner decision is final)."""

    code = "already_decided"


class NoAdminConfigured(DomainError):
    """Moderation is needed but no admin is configured for this deployment."""

    code = "no_admin_configured"


class NotVerified(Forbidden):
    code = "not_verified"
