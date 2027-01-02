# backend/tests/unit/test_sse.py
import asyncio

from app.agent.events import EventType, RunEvent
from app.utils.sse import KEEP_ALIVE, stream_queue


EVENT = RunEvent(EventType.MESSAGE_DELTA, {"text": "Hi"})


async def test_sends_every_event_then_ends():
    queue = asyncio.Queue()
    for item in (EVENT, EVENT, None):
        queue.put_nowait(item)

    assert [chunk async for chunk in stream_queue(queue)] == [EVENT.to_sse()] * 2


async def test_keeps_the_connection_alive_while_nothing_happens():
    queue = asyncio.Queue()
    stream = stream_queue(queue, keep_alive_seconds=0.01)

    assert await anext(stream) == KEEP_ALIVE

    queue.put_nowait(EVENT)
    assert await anext(stream) == EVENT.to_sse()
