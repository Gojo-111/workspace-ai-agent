# backend/app/ai/provider.py
import json
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Mapping, Optional, Union


def parse_arguments(raw: Any) -> Dict[str, Any]:
    """
    Read the arguments of a tool call, which the LLM can get wrong.

    Anything unreadable becomes empty arguments. The tool's schema then rejects the
    call, and the agent is told what's missing instead of the whole run failing.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return {}

    return dict(raw) if isinstance(raw, Mapping) else {}


class LLMProvider(ABC):
    """Abstract interface for LLM providers (OpenAI, Ollama, etc.)."""

    @abstractmethod
    async def generate(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """
        Generate a complete (non-streaming) response.

        Args:
            messages: List of message dicts with 'role' and 'content'. An assistant
                message can carry the 'tool_calls' it made, in the shape returned
                below. A 'tool' message has the matching 'tool_call_id'.
            tools: Optional list of tool definitions (name, description, parameters).
            **kwargs: Provider-specific options (temperature, max_tokens, etc.).

        Returns:
            A dict with at least:
                - "content": the text response (str), or None if tool call.
                - "tool_calls": optional list of tool call dicts.
        """
        pass

    @abstractmethod
    async def stream(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> AsyncIterator[Union[str, Dict[str, Any]]]:
        """
        Stream a response incrementally.

        Args:
            messages: List of message dicts with 'role' and 'content'.
            tools: Optional list of tool definitions.
            **kwargs: Provider-specific options.

        Yields:
            Text chunks (str) as they become available, then exactly one dict with the
            complete response, in the same shape that generate() returns. Tool calls
            are only in that last item, they're useless until they are complete.
        """
        pass