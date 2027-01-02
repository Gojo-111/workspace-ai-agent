# backend/app/agent/errors.py
"""Decides which tool errors are temporary, and what the user is told about them."""
import httpx
from googleapiclient.errors import HttpError
from httplib2 import ServerNotFoundError

from app.google.client_factory import GoogleNotConnectedError


TEMPORARY_STATUSES = {429, 500, 502, 503, 504}

PRODUCT_NAMES = {
    "drive": "Google Drive",
    "docs": "Google Docs",
    "sheets": "Google Sheets",
    "gmail": "Gmail",
}


def http_status(exc: Exception) -> int | None:
    """Return the HTTP status behind an exception, if there is one."""
    if isinstance(exc, HttpError):
        return int(exc.resp.status)
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code
    return None


def describe_type(exc: Exception) -> str:
    """
    Name an error without its message, like "HttpError 403".

    The message can contain a search query or part of a document. This can't, so
    it's safe to log and to keep.
    """
    status = http_status(exc)
    name = type(exc).__name__

    return f"{name} {status}" if status else name


def is_temporary(exc: Exception) -> bool:
    """Whether trying again later could work (rate limit, outage, bad network)."""
    if http_status(exc) in TEMPORARY_STATUSES:
        return True

    return isinstance(
        exc,
        (TimeoutError, ConnectionError, ServerNotFoundError, httpx.TransportError),
    )


def friendly_tool_error(tool_name: str, exc: Exception) -> str:
    """Explain a failed tool call to the user, without any internal detail."""
    product = PRODUCT_NAMES.get(tool_name.split("_")[0], "Google Workspace")

    if is_temporary(exc) and tool_name.startswith("gmail_send"):
        return (
            "Something went wrong while sending the email, and I can't tell whether "
            "it went out. Please check your Sent folder before trying again."
        )

    if is_temporary(exc):
        return (
            f"I couldn't reach {product} right now. "
            "Please try again in a few minutes."
        )

    # httpx is only used for the OAuth refresh, which fails when access was revoked
    if isinstance(exc, (GoogleNotConnectedError, httpx.HTTPStatusError)):
        return "Your Google account isn't connected anymore. Please sign in again."

    if http_status(exc) in (401, 403):
        return (
            f"I don't have permission to do that in {product}. "
            "Check that you have access to it, or sign in again."
        )

    return f"I wasn't able to complete that in {product}."
