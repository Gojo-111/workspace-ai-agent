# backend/app/agent/nodes/policy_check_node.py
from typing import Any, Dict

from app.agent.policy_check import check_policy
from app.agent.state import AgentState


FORBIDDEN_MESSAGE = (
    "I can't do that. It's not one of the actions I'm able to perform "
    "in your Google Workspace."
)


async def policy_check_node(state: AgentState) -> Dict[str, Any]:
    """
    Deterministic security check on the requested tool call.

    Attaches the decision to the state. A forbidden call also ends the run here,
    with a message for the user.
    """
    tool_call = state.tool_calls[0]
    result = check_policy(tool_call.name, tool_call.arguments)

    if result.is_forbidden():
        return {
            "policy_result": result,
            "error": result.reason,
            "final_response": FORBIDDEN_MESSAGE,
            "tool_calls": [],
        }

    return {"policy_result": result}
