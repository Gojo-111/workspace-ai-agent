# backend/tests/unit/test_provider_streaming.py
"""A tool call must come out of a stream exactly like it does out of generate()."""
from unittest.mock import AsyncMock, patch

from ollama import ChatResponse
from openai.types.chat import ChatCompletionChunk

from app.ai.ollama_provider import OllamaProvider
from app.ai.openai_provider import OpenAIProvider


SEARCH_CALL = {
    "id": "call_a",
    "type": "function",
    "function": {"name": "drive_search", "arguments": {"query": "resume"}},
}


async def as_stream(items):
    for item in items:
        yield item


def openai_chunk(**delta) -> ChatCompletionChunk:
    """Build a real OpenAI object, so the test fails if its shape is misused."""
    choices = [{"index": 0, "delta": delta}] if delta else []
    return ChatCompletionChunk.model_validate(
        {
            "id": "x",
            "created": 0,
            "model": "x",
            "object": "chat.completion.chunk",
            "choices": choices,
        }
    )


def openai_piece(index: int = 0, id: str | None = None, **function) -> dict:
    return {"tool_calls": [{"index": index, "id": id, "function": function}]}


async def stream_openai(chunks) -> list:
    with patch("app.ai.openai_provider.AsyncOpenAI") as client_class:
        create = AsyncMock(return_value=as_stream(chunks))
        client_class.return_value.chat.completions.create = create
        return [item async for item in OpenAIProvider().stream(messages=[])]


async def test_openai_tool_call_is_put_back_together():
    items = await stream_openai(
        [
            openai_chunk(content="Let me look."),
            openai_chunk(**openai_piece(id="call_a", name="drive_search", arguments="")),
            openai_chunk(**openai_piece(arguments='{"query": ')),
            openai_chunk(**openai_piece(arguments='"resume"}')),
            openai_chunk(),  # the last chunk can have no choices at all
        ]
    )

    assert items == [
        "Let me look.",
        {"content": "Let me look.", "tool_calls": [SEARCH_CALL]},
    ]


async def test_openai_parallel_tool_calls_are_not_mixed_up():
    items = await stream_openai(
        [
            openai_chunk(**openai_piece(0, "call_a", name="drive_search", arguments="")),
            openai_chunk(**openai_piece(1, "call_b", name="docs_get", arguments="{}")),
            openai_chunk(**openai_piece(0, arguments='{"query": "resume"}')),
        ]
    )

    assert items[-1]["tool_calls"][0] == SEARCH_CALL
    assert items[-1]["tool_calls"][1]["function"]["name"] == "docs_get"


async def test_ollama_tool_call_comes_after_the_text():
    function = {"name": "drive_search", "arguments": {"query": "resume"}}
    chunks = [
        ChatResponse(message={"role": "assistant", "content": "Let me look."}),
        ChatResponse(message={"role": "assistant", "tool_calls": [{"function": function}]}),
    ]

    with patch("app.ai.ollama_provider.AsyncClient") as client_class:
        client_class.return_value.chat = AsyncMock(return_value=as_stream(chunks))
        items = [item async for item in OllamaProvider().stream(messages=[])]

    assert items == [
        "Let me look.",
        {"content": "Let me look.", "tool_calls": [{**SEARCH_CALL, "id": "call_0"}]},
    ]
