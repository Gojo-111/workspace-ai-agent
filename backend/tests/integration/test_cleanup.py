# backend/tests/integration/test_cleanup.py
import asyncio
from unittest.mock import AsyncMock

from app.services.cleanup import clean_up_forever


async def test_cleanup_repeats_even_after_a_failure(session_factory, monkeypatch):
    third_time = asyncio.Event()

    async def fail_abandoned_runs(db):
        if sweep.call_count == 1:
            raise ConnectionError("database is down")
        if sweep.call_count == 3:
            third_time.set()
        return 0

    sweep = AsyncMock(side_effect=fail_abandoned_runs)
    monkeypatch.setattr("app.services.cleanup.fail_abandoned_runs", sweep)

    task = asyncio.create_task(clean_up_forever(session_factory, interval_seconds=0))
    await asyncio.wait_for(third_time.wait(), timeout=2)
    task.cancel()
