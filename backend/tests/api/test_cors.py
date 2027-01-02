# backend/tests/api/test_cors.py
"""
The browser hides any response without CORS headers from the extension, so it
couldn't tell "slow down" from "the server is down".
"""
from app.config.settings import settings
from app.main import rate_limiter


HEADERS = {"Origin": settings.cors_allowed_origin}


async def test_rate_limit_errors_are_readable_by_the_extension(client):
    limit = rate_limiter.default_rule.limit
    for _ in range(limit):
        await client.get("/api/v1/auth/me", headers=HEADERS)

    response = await client.get("/api/v1/auth/me", headers=HEADERS)

    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == HEADERS["Origin"]


async def test_csrf_errors_are_readable_by_the_extension(client):
    client.cookies.set("waa_session", "anything")

    response = await client.post("/api/v1/auth/logout", headers=HEADERS)

    assert response.status_code == 403
    assert response.headers["access-control-allow-origin"] == HEADERS["Origin"]


async def test_other_origins_are_not_allowed(client):
    response = await client.get(
        "/api/v1/auth/me", headers={"Origin": "https://evil.example.com"}
    )

    assert "access-control-allow-origin" not in response.headers
