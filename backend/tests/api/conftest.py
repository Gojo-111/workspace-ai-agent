# backend/tests/api/conftest.py
import pytest
from fastapi import Response

from app.auth.session_manager import SESSION_COOKIE_NAME, create_session
from app.middleware.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME


@pytest.fixture
def sign_in(client, db_session):
    """Sign the test client in as a user, CSRF token included."""

    async def sign_in_as(user) -> None:
        _, cookie = await create_session(db_session, user.id, Response())
        await db_session.commit()
        client.cookies.set(SESSION_COOKIE_NAME, cookie)
        client.cookies.set(CSRF_COOKIE_NAME, "csrf-token")
        client.headers[CSRF_HEADER_NAME] = "csrf-token"

    return sign_in_as
