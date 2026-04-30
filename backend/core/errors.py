"""
core/errors.py
--------------
Custom exception classes and error handling for ARIA.

All errors in ARIA follow one consistent JSON shape:
{
    "error":      "SHORT_CODE",
    "message":    "Human readable explanation",
    "request_id": "uuid-for-tracing",
    "details":    {}  (optional extra context)
}

This makes frontend error handling predictable — the UI always
knows exactly where to find the error message and code.
"""

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from typing import Optional, Any
import uuid


# ── CUSTOM EXCEPTION CLASSES ────────────────────────────────

class ARIAException(Exception):
    """
    Base exception for all ARIA-specific errors.
    All custom exceptions inherit from this.

    Args:
        message:    Human readable error description
        code:       Short uppercase error code (e.g. "SESSION_NOT_FOUND")
        status_code: HTTP status code to return
        details:    Optional dict with extra context
    """
    def __init__(
        self,
        message:     str,
        code:        str  = "ARIA_ERROR",
        status_code: int  = 500,
        details:     Optional[dict] = None
    ):
        self.message     = message
        self.code        = code
        self.status_code = status_code
        self.details     = details or {}
        super().__init__(message)


class SessionNotFoundError(ARIAException):
    """Raised when an interview session ID does not exist."""
    def __init__(self, session_id: str):
        super().__init__(
            message     = f"Interview session not found.",
            code        = "SESSION_NOT_FOUND",
            status_code = 404,
            details     = {"session_id": session_id}
        )


class SessionIncompleteError(ARIAException):
    """Raised when trying to generate from an incomplete interview."""
    def __init__(self, session_id: str):
        super().__init__(
            message     = "Interview is not complete. Answer all questions first.",
            code        = "SESSION_INCOMPLETE",
            status_code = 400,
            details     = {"session_id": session_id}
        )


class InvalidSessionIDError(ARIAException):
    """Raised when a session ID is not a valid UUID format."""
    def __init__(self, session_id: str):
        super().__init__(
            message     = "Invalid session ID format.",
            code        = "INVALID_SESSION_ID",
            status_code = 400,
            details     = {"session_id": session_id}
        )


class TranscriptionError(ARIAException):
    """Raised when Whisper fails to transcribe audio."""
    def __init__(self, reason: str = "Unknown transcription error"):
        super().__init__(
            message     = "Failed to transcribe audio. Please try again.",
            code        = "TRANSCRIPTION_FAILED",
            status_code = 422,
            details     = {"reason": reason}
        )


class AudioTooLargeError(ARIAException):
    """Raised when uploaded audio exceeds the size limit."""
    def __init__(self, size_bytes: int, max_bytes: int):
        mb = size_bytes / 1024 / 1024
        max_mb = max_bytes / 1024 / 1024
        super().__init__(
            message     = f"Audio file too large ({mb:.1f}MB). Maximum is {max_mb:.0f}MB.",
            code        = "AUDIO_TOO_LARGE",
            status_code = 413,
            details     = {"size_bytes": size_bytes, "max_bytes": max_bytes}
        )


class GenerationError(ARIAException):
    """Raised when Claude fails to generate valid app code."""
    def __init__(self, reason: str = "Unknown generation error"):
        super().__init__(
            message     = "App generation failed. Please try again.",
            code        = "GENERATION_FAILED",
            status_code = 500,
            details     = {"reason": reason}
        )


class AppNotFoundError(ARIAException):
    """Raised when an app ID does not exist in the database."""
    def __init__(self, app_id: str):
        super().__init__(
            message     = "App not found.",
            code        = "APP_NOT_FOUND",
            status_code = 404,
            details     = {"app_id": app_id}
        )


class RateLimitError(ARIAException):
    """Raised when a user exceeds their request rate limit."""
    def __init__(self):
        super().__init__(
            message     = "Too many requests. Please wait a moment and try again.",
            code        = "RATE_LIMIT_EXCEEDED",
            status_code = 429,
        )


class TokenLimitError(ARIAException):
    """Raised when a user exceeds their plan's token limit."""
    def __init__(self, plan: str, used: int, limit: int):
        super().__init__(
            message     = f"You have reached your {plan} plan token limit. "
                          f"Upgrade to continue.",
            code        = "TOKEN_LIMIT_EXCEEDED",
            status_code = 402,
            details     = {"plan": plan, "used": used, "limit": limit}
        )


# ── ERROR RESPONSE BUILDER ──────────────────────────────────

def build_error_response(
    request_id:  str,
    code:        str,
    message:     str,
    status_code: int,
    details:     Optional[dict] = None,
    show_details: bool = True
) -> JSONResponse:
    """
    Builds a standardized JSON error response.

    Every error response from ARIA has the same shape so the
    frontend always knows where to find the error message and code.

    Args:
        request_id:  UUID identifying this specific request
        code:        Short uppercase error code
        message:     Human readable explanation
        status_code: HTTP status code
        details:     Optional extra context (hidden in production)
        show_details: Whether to include details (False in production)

    Returns:
        JSONResponse with consistent error shape
    """
    body: dict[str, Any] = {
        "error":      code,
        "message":    message,
        "request_id": request_id,
    }

    if show_details and details:
        body["details"] = details

    return JSONResponse(content=body, status_code=status_code)


# ── EXCEPTION HANDLERS ──────────────────────────────────────

async def aria_exception_handler(
    request: Request,
    exc:     ARIAException
) -> JSONResponse:
    """
    Handles all ARIAException subclasses.
    Registered in main.py so FastAPI calls this automatically.
    """
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

    print(f"[error] {request.method} {request.url.path} → "
          f"{exc.code}: {exc.message}")

    from core.config import settings
    return build_error_response(
        request_id   = request_id,
        code         = exc.code,
        message      = exc.message,
        status_code  = exc.status_code,
        details      = exc.details,
        show_details = settings.is_development()
    )


async def http_exception_handler(
    request: Request,
    exc:     HTTPException
) -> JSONResponse:
    """
    Handles FastAPI's built-in HTTPException.
    Converts it to ARIA's standard error shape.
    """
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

    print(f"[error] {request.method} {request.url.path} → "
          f"HTTP {exc.status_code}: {exc.detail}")

    return build_error_response(
        request_id  = request_id,
        code        = f"HTTP_{exc.status_code}",
        message     = str(exc.detail),
        status_code = exc.status_code,
    )


async def unhandled_exception_handler(
    request: Request,
    exc:     Exception
) -> JSONResponse:
    """
    Catches any exception not handled elsewhere.
    Last line of defence — should rarely be triggered.
    """
    import traceback
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

    print(f"[error] UNHANDLED {request.method} {request.url.path}")
    print(traceback.format_exc())

    from core.config import settings
    return build_error_response(
        request_id   = request_id,
        code         = "INTERNAL_ERROR",
        message      = str(exc) if settings.is_development()
                       else "An internal error occurred. Please try again.",
        status_code  = 500,
        show_details = settings.is_development()
    )