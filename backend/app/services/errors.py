"""Typed domain exceptions shared across REST API and MCP server."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Base structured error mapped cleanly to HTTP responses and MCP tool errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "DOMAIN_ERROR",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}

    def to_payload(self) -> dict[str, Any]:
        return {
            "detail": self.message,
            "code": self.code,
            "details": self.details,
        }


class AuthError(DomainError):
    def __init__(
        self,
        message: str = "Authentication required",
        *,
        code: str = "UNAUTHORIZED",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=401, details=details)


class NotFoundError(DomainError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "NOT_FOUND",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=404, details=details)


class ConflictError(DomainError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "CONFLICT",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=409, details=details)


class GuardrailViolationError(DomainError):
    """Raised when a deterministic safety/commerce guardrail rejects an operation."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=status_code, details=details)


def unwrap_domain_error(exc: BaseException) -> DomainError | None:
    """Recursively extract a DomainError wrapped inside an anyio/TaskGroup BaseExceptionGroup."""
    if isinstance(exc, DomainError):
        return exc
    if isinstance(exc, BaseExceptionGroup):
        for sub in exc.exceptions:
            found = unwrap_domain_error(sub)
            if found is not None:
                return found
    return None
