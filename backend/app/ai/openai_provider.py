# backend/app/ai/openai_provider.py
import json
from typing import Any, AsyncIterator, Dict, List, Optional, Union

from openai import AsyncOpenAI

from app.config.settings import settings
from app.ai.provider import LLMProvider, parse_arguments


def _to_openai_message(message: Dict[str, Any]) -> Dict[str, Any]:
    """OpenAI wants past tool call arguments back as a JSON string, not an object."""
    if not message.get("tool_calls"):
        return message

    return {
        **message,
        "tool_calls": [
            {
                **call,
                "function": {
                    **call["function"],
                    "arguments": json.dumps(call["function"]["arguments"]),
                },
            }
            for call in message["tool_calls"]
        ],
    }


class OpenAIProvider(LLMProvider):
    """OpenAI implementation of the LLM provider interface."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def generate(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a non-streaming response from OpenAI."""
        params: Dict[str, Any] = {
            "model": kwargs.get("model", "gpt-4o-mini"),
            "messages": [_to_openai_message(m) for m in messages],
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens", 4096),
        }

        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        response = await self.client.chat.completions.create(**params)

        choice = response.choices[0]
        message = choice.message

        result: Dict[str, Any] = {
            "content": message.content,
        }

        if message.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": parse_arguments(tc.function.arguments),
                    },
                }
                for tc in message.tool_calls
            ]

        return result

    async def stream(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> AsyncIterator[Union[str, Dict[str, Any]]]:
        """Stream text chunks from OpenAI, then the complete response."""
        params: Dict[str, Any] = {
            "model": kwargs.get("model", "gpt-4o-mini"),
            "messages": [_to_openai_message(m) for m in messages],
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens", 4096),
            "stream": True,
        }

        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        stream = await self.client.chat.completions.create(**params)

        text = ""
        tool_calls: Dict[int, Dict[str, str]] = {}

        async for chunk in stream:
            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta
            if delta.content:
                text += delta.content
                yield delta.content

            # A tool call arrives in pieces: first its ID and name, then its
            # arguments a few characters at a time
            for piece in delta.tool_calls or []:
                call = tool_calls.setdefault(
                    piece.index, {"id": "", "name": "", "arguments": ""}
                )
                call["id"] = piece.id or call["id"]
                if piece.function:
                    call["name"] = piece.function.name or call["name"]
                    call["arguments"] += piece.function.arguments or ""

        result: Dict[str, Any] = {"content": text or None}

        if tool_calls:
            result["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["name"],
                        "arguments": parse_arguments(call["arguments"]),
                    },
                }
                for _, call in sorted(tool_calls.items())
            ]

        yield result