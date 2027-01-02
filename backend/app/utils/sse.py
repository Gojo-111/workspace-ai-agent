# backend/app/utils/sse.py
import asyncio
from typing import AsyncIterator, Optional, Protocol


# Proxies close a connection that looks idle, and an LLM can think for a while
KEEP_ALIVE_SECONDS = 15.0

# A comment line, which SSE clients ignore
KEEP_ALIVE = ": keep-alive\n\n"

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # stops proxies from holding events back
}


class SSEEvent(Protocol):
    def to_sse(self) -> str: ...


async def stream_queue(
    queue: asyncio.Queue[Optional[SSEEvent]],
    keep_alive_seconds: float = KEEP_ALIVE_SECONDS,
) -> AsyncIterator[str]:
    """Turn a queue of events into an SSE body. Ends when the queue gives None."""
    while True:
        try:
            event = await asyncio.wait_for(queue.get(), keep_alive_seconds)
        except TimeoutError:
            yield KEEP_ALIVE
            continue

        if event is None:
            return

        yield event.to_sse()
