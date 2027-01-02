# backend/tests/fakes.py
import re
from unittest.mock import AsyncMock


class FakeLLM:
    """
    An LLM provider that gives prepared responses.

    Set `respond.side_effect` to the responses, in the shape that generate() returns.
    Text is streamed word by word, like a real provider does.
    """

    def __init__(self) -> None:
        self.respond = AsyncMock()

    async def stream(self, messages, tools=None):
        response = await self.respond(messages=messages, tools=tools)

        for word in re.findall(r"\S+\s*", response.get("content") or ""):
            yield word

        yield response


def answer(text: str) -> dict:
    """An LLM response that ends the run."""
    return {"content": text}


def call(name: str, **arguments) -> dict:
    """An LLM response that asks for a tool."""
    return {
        "content": None,
        "tool_calls": [
            {
                "id": f"call_{name}",
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ],
    }
