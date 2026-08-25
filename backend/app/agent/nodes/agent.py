# backend/app/agent/nodes/agent.py
from typing import Any, Dict, List, Optional

from app.agent.state import AgentState, Message, ToolCall
from app.agent.tools.registry import get_all_tool_definitions
from app.ai.provider_factory import get_provider
from app.ai.prompts.system_prompt import SYSTEM_PROMPT
from app.ai.prompts.developer_prompt import DEVELOPER_PROMPT


def _build_messages(state: AgentState) -> List[Dict[str, str]]:
    """Build the message list for the LLM from the conversation history."""
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "developer", "content": DEVELOPER_PROMPT},
    ]

    # Add conversation history
    for msg in state.messages:
        messages.append({"role": msg.role, "content": msg.content})

    return messages


def _parse_llm_response(
    response: Dict[str, Any],
) -> tuple[Optional[str], Optional[List[ToolCall]]]:
    """
    Parse the LLM response into either a final answer or a list of tool calls.

    Returns:
        (final_response, tool_calls) where one will be None and the other will be set.
    """
    content = response.get("content")
    raw_tool_calls = response.get("tool_calls")

    # If there's content, it's a final answer
    if content:
        return content, None

    # If there are tool calls, parse them
    if raw_tool_calls:
        tool_calls = []
        for tc in raw_tool_calls:
            tool_calls.append(
                ToolCall(
                    id=tc.get("id", f"call_{len(tool_calls)}"),
                    name=tc.get("function", {}).get("name", ""),
                    arguments=tc.get("function", {}).get("arguments", {}),
                )
            )
        return None, tool_calls

    # Neither content nor tool calls. This shouldn't happen.
    return "I'm not sure how to respond to that.", None


async def agent_node(state: AgentState) -> Dict[str, Any]:
    """
    The reasoning and tool selection node.

    Calls the active LLM provider with the conversation history and available tools.
    Returns either a final answer or a requested tool call.
    """
    # Increment iteration count
    state.iteration += 1

    # Build messages with system and developer prompts plus conversation history
    messages = _build_messages(state)

    # Get available tools for the LLM
    tools = get_all_tool_definitions()

    # Get the active LLM provider
    provider = get_provider()

    try:
        # Generate the response
        response = await provider.generate(
            messages=messages,
            tools=tools if tools else None,
        )

        # Parse the response
        final_response, tool_calls = _parse_llm_response(response)

        # Prepare the state update
        update: Dict[str, Any] = {
            "iteration": state.iteration,
        }

        if final_response:
            # The agent is done. It has a final answer.
            update["final_response"] = final_response
            update["tool_calls"] = []
        elif tool_calls:
            # The agent wants to call tools
            update["tool_calls"] = tool_calls
            update["final_response"] = None
        else:
            # Fallback. Shouldn't happen.
            update["final_response"] = "I wasn't able to process that request. Could you try rephrasing it?"
            update["tool_calls"] = []

        return update

    except Exception as e:
        # LLM provider failed. Return a friendly error.
        error_msg = "I encountered an error while trying to process your request. Please try again later."
        return {
            "error": str(e),
            "final_response": error_msg,
            "tool_calls": [],
        }