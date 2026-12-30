# backend/tests/unit/test_provider_messages.py
"""Each provider must accept the tool history that the agent node sends."""
import json

from ollama import Message as OllamaMessage

from app.ai.ollama_provider import _to_ollama_message
from app.ai.openai_provider import _to_openai_message


TOOL_CALL_MESSAGE = {
    "role": "assistant",
    "content": "",
    "tool_calls": [
        {
            "id": "call_a",
            "type": "function",
            "function": {"name": "drive_search", "arguments": {"query": "resume"}},
        }
    ],
}


def test_openai_gets_arguments_as_a_json_string():
    converted = _to_openai_message(TOOL_CALL_MESSAGE)

    arguments = converted["tool_calls"][0]["function"]["arguments"]
    assert json.loads(arguments) == {"query": "resume"}


def test_openai_conversion_does_not_change_the_original():
    _to_openai_message(TOOL_CALL_MESSAGE)

    function = TOOL_CALL_MESSAGE["tool_calls"][0]["function"]
    assert function["arguments"] == {"query": "resume"}


def test_openai_plain_messages_are_untouched():
    message = {"role": "user", "content": "Hi"}

    assert _to_openai_message(message) == message


def test_ollama_developer_prompt_becomes_a_system_message():
    converted = _to_ollama_message({"role": "developer", "content": "Guidelines"})

    assert converted == {"role": "system", "content": "Guidelines"}


def test_ollama_accepts_tool_calls_and_results():
    call = OllamaMessage(**_to_ollama_message(TOOL_CALL_MESSAGE))
    result = _to_ollama_message(
        {"role": "tool", "content": "[]", "tool_call_id": "call_a"}
    )

    assert call.tool_calls[0].function.arguments == {"query": "resume"}
    assert result == {"role": "tool", "content": "[]"}
