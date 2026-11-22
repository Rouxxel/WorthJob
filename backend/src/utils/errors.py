"""
#############################################################################
### Error handling file
###
### @file errors.py
### @author WorthJob team
### @date 2026
#############################################################################

Application error type and global exception handlers.

Every error response has the same JSON shape::

    {"error_code": "NOT_FOUND", "message": "Resource not found."}

Internal details (stack traces, SQL, provider messages, request bodies) are
logged server-side only and never returned to clients (PRD §21.14).
"""

# Native imports
from typing import Any, Optional

# Third-party imports
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Other files imports
from src.utils.custom_logger import log_handler

"""VARIABLES-----------------------------------------------------------"""
STATUS_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}

DEFAULT_MESSAGES = {
    404: "Resource not found.",
    405: "Method not allowed.",
    500: "An unexpected error occurred. Please try again later.",
}


class AppError(Exception):
    """
    Domain error carrying an HTTP status, a stable error code and a public message.

    Parameters:
        status_code (int): HTTP status to return.
        error_code (str): Stable, documented code (see documentation/API.md).
        message (str): Safe, user-facing message.
    """

    def __init__(self, status_code: int, error_code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


"""METHODS-----------------------------------------------------------"""


def error_body(error_code: str, message: str, details: Optional[list] = None) -> dict[str, Any]:
    """
    Build the standard error payload.

    Parameters:
        error_code (str): Stable error code.
        message (str): Public message.
        details (list | None): Optional safe details (for example field names).

    Returns:
        dict: JSON-serializable error body.
    """
    body: dict[str, Any] = {"error_code": error_code, "message": message}
    if details:
        body["details"] = details
    return body


def _code_for(status_code: int) -> str:
    return STATUS_ERROR_CODES.get(status_code, "ERROR" if status_code < 500 else "INTERNAL_ERROR")


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Return an AppError as the standard JSON error."""
    return JSONResponse(
        status_code=exc.status_code, content=error_body(exc.error_code, exc.message)
    )


async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Return HTTP exceptions (including router 404/405) in the standard shape."""
    message = exc.detail if isinstance(exc.detail, str) else ""
    if not message or message in ("Not Found", "Method Not Allowed"):
        message = DEFAULT_MESSAGES.get(exc.status_code, "Request failed.")
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(_code_for(exc.status_code), message),
        headers=getattr(exc, "headers", None),
    )


async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return request validation errors without echoing submitted values."""
    details = [
        {"field": ".".join(str(part) for part in error.get("loc", ())), "issue": error.get("msg")}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_body("VALIDATION_ERROR", "The request is invalid.", details),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log unexpected errors server-side and return a generic 500."""
    log_handler.error(
        "Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path, exc_info=exc
    )
    return JSONResponse(
        status_code=500, content=error_body("INTERNAL_ERROR", DEFAULT_MESSAGES[500])
    )


def register_exception_handlers(app: FastAPI) -> None:
    """
    Register all global exception handlers on the app.

    Parameters:
        app (FastAPI): The application instance.
    """
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
