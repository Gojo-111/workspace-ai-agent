from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.agent.tools.registry import ALL_TOOLS
from app.database.base import Base
from app.database.session import get_db, get_session_factory
from app.models.user import User
from app.main import app, rate_limiter
from app.config.settings import settings
from fakes import FakeLLM


test_engine = create_async_engine(
    settings.test_database_url or settings.database_url,
    pool_pre_ping=True,
)

TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def test_database():
    """Create the test schema once and remove it after the test run."""

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)

    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    """
    Provide a database session for a test.

    The session runs inside an outer transaction that is always rolled back.
    The code under test can call commit() like it does in production, and
    nothing leaks into the next test.
    """

    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        async with TestSessionLocal(
            bind=connection,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

        await transaction.rollback()


@pytest.fixture
def session_factory(db_session: AsyncSession):
    """Make background runs use the test's session, so they are rolled back too."""

    @asynccontextmanager
    async def factory():
        yield db_session

    return factory


@pytest.fixture
def llm(monkeypatch) -> AsyncMock:
    """A fake LLM. Set `llm.side_effect` to the responses it should give, in order."""
    provider = FakeLLM()
    monkeypatch.setattr("app.agent.nodes.agent.get_provider", lambda: provider)
    return provider.respond


@pytest.fixture
def fake_tool(monkeypatch):
    """Replace what a registered tool does, so nothing ever reaches Google."""

    def replace(name: str, implementation) -> None:
        monkeypatch.setitem(
            ALL_TOOLS, name, {**ALL_TOOLS[name], "implementation": implementation}
        )

    return replace


@pytest_asyncio.fixture
async def client(db_session: AsyncSession, session_factory) -> AsyncClient:
    """Provide an async HTTP client using the test database."""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    rate_limiter.requests.clear()

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def user_factory(db_session: AsyncSession):
    """Factory for creating test users."""

    async def create_user(
        email: str = "test@example.com",
        name: str = "Test User",
    ) -> User:
        user = User(
            email=email,
            name=name,
        )

        db_session.add(user)
        await db_session.flush()

        return user

    return create_user