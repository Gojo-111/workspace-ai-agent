# backend/tests/unit/test_agent_errors.py
import httpx
import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from app.agent.errors import describe_type, friendly_tool_error, is_temporary
from app.google.client_factory import GoogleNotConnectedError


def google_error(status: int) -> HttpError:
    return HttpError(Response({"status": status}), b"internal detail")


def refresh_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://oauth2.googleapis.com/token")
    return httpx.HTTPStatusError(
        "internal detail", request=request, response=httpx.Response(status)
    )


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_rate_limits_and_outages_are_temporary(status):
    assert is_temporary(google_error(status))


@pytest.mark.parametrize("exc", [TimeoutError(), ConnectionError()])
def test_network_problems_are_temporary(exc):
    assert is_temporary(exc)


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_errors_are_not_temporary(status):
    assert not is_temporary(google_error(status))


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (google_error(503), "couldn't reach Google Drive"),
        (google_error(403), "don't have permission"),
        (GoogleNotConnectedError("internal detail"), "sign in again"),
        (refresh_error(400), "sign in again"),
        (refresh_error(503), "couldn't reach Google Drive"),
        (ValueError("internal detail"), "wasn't able to complete that"),
    ],
)
def test_user_gets_a_helpful_message_without_internals(exc, expected):
    message = friendly_tool_error("drive_search", exc)

    assert expected in message
    assert "internal detail" not in message


def test_error_type_never_contains_the_message():
    assert describe_type(google_error(403)) == "HttpError 403"
    assert describe_type(ValueError("internal detail")) == "ValueError"


def test_user_is_told_to_check_after_an_unclear_send():
    message = friendly_tool_error("gmail_send_message", TimeoutError())

    assert "Sent folder" in message
