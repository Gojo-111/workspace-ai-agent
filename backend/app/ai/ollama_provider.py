# backend/app/ai/ollama_provider.py
from typing import Any, AsyncIterator, Dict, List, Optional, Union

from ollama import AsyncClient

from app.config.settings import settings
from app.ai.provider import LLMProvider, parse_arguments


def _to_ollama_message(message: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ollama has no "developer" role, and matches tool results by order instead of ID.
    """
    converted = {k: v for k, v in message.items() if k != "tool_call_id"}

    if converted["role"] == "developer":
        converted["role"] = "system"

    return converted


def _convert_tool_calls(tool_calls: Any) -> List[Dict[str, Any]]:
    """Ollama doesn't always give a tool call an ID, so make one up if needed."""
    return [
        {
            "id": tc.get("id") or f"call_{i}",
            "type": "function",
            "function": {
                "name": tc["function"]["name"],
                "arguments": parse_arguments(tc["function"]["arguments"]),
            },
        }
        for i, tc in enumerate(tool_calls)
    ]


class OllamaProvider(LLMProvider):
    """Ollama implementation of the LLM provider interface."""

    def __init__(self) -> None:
        base_url = settings.ollama_base_url or "http://localhost:11434"
        self.client = AsyncClient(host=base_url)

    async def generate(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a non‑streaming response from Ollama."""
        params: Dict[str, Any] = {
            "model": kwargs.get("model", "llama3.2"),
            "messages": [_to_ollama_message(m) for m in messages],
            "stream": False,
            "options": {
                "temperature": kwargs.get("temperature", 0.7),
                "num_predict": kwargs.get("max_tokens", 4096),
            },
        }

        if tools:
            params["tools"] = tools

        response = await self.client.chat(**params)

        message = response["message"]

        result: Dict[str, Any] = {
            "content": message.get("content"),
        }

        if message.get("tool_calls"):
            result["tool_calls"] = _convert_tool_calls(message["tool_calls"])

        return result

    async def stream(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> AsyncIterator[Union[str, Dict[str, Any]]]:
        """Stream text chunks from Ollama, then the complete response."""
        params: Dict[str, Any] = {
            "model": kwargs.get("model", "llama3.2"),
            "messages": [_to_ollama_message(m) for m in messages],
            "stream": True,
            "options": {
                "temperature": kwargs.get("temperature", 0.7),
                "num_predict": kwargs.get("max_tokens", 4096),
            },
        }

        if tools:
            params["tools"] = tools

        text = ""
        tool_calls: List[Any] = []

        async for chunk in await self.client.chat(**params):
            message = chunk["message"]

            if message.get("content"):
                text += message["content"]
                yield message["content"]

            # Unlike OpenAI, Ollama sends each tool call in one piece
            tool_calls.extend(message.get("tool_calls") or [])

        result: Dict[str, Any] = {"content": text or None}

        if tool_calls:
            result["tool_calls"] = _convert_tool_calls(tool_calls)

        yield result