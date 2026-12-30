# backend/app/agent/nodes/policy_check_node.py
from app.agent.policy_check import check_policy
from app.agent.state import AgentState


async def policy_check_node(state: AgentState) -> dict:
    """
    Deterministic security check on tool calls.

    Returns the policy result attached to the state.
    """
    if not state.tool_calls:
        # No tool calls to check. Shouldn't happen in normal flow.
        return {
            "policy_result": check_policy("", {})
        }

    # Check the first tool call
    tool_call = state.tool_calls[0]
    result = check_policy(tool_call.name, tool_call.arguments)

    return {"policy_result": result}