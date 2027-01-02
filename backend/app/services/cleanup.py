# backend/app/services/cleanup.py
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.errors import describe_type
from app.agent.runs import fail_abandoned_runs
from app.database.session import get_session_factory


logger = logging.getLogger(__name__)

CLEANUP_INTERVAL_SECONDS = 300.0


async def clean_up_forever(
    session_factory: Callable[[], AsyncSession],
    interval_seconds: float = CLEANUP_INTERVAL_SECONDS,
) -> None:
    """Close abandoned runs now and then. A failure is only retried next time."""
    while True:
        try:
            async with session_factory() as db:
                closed = await fail_abandoned_runs(db)
            if closed:
                logger.warning("Closed %d abandoned runs", closed)
        except Exception as exc:
            logger.error("Cleanup failed: %s", describe_type(exc))

        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run the cleanup for as long as the app is up."""
    task = asyncio.create_task(clean_up_forever(get_session_factory()))
    yield
    task.cancel()
