# backend/tests/unit/test_policy_check_node.py
from uuid import uuid4

import pytest

from app.agent.nodes.policy_check_node import FORBIDDEN_MESSAGE, policy_check_node
from app.agent.state import AgentState, ToolCall


async def check(tool_name: str) -> dict:
    call = ToolCall(id="call_a", name=tool_name, arguments={})
    return await policy_check_node(AgentState(user_id=uuid4(), tool_calls=[call]))


async def test_allowed_tool_keeps_the_run_going():
    update = await check("drive_search")

    assert update["policy_result"].is_allowed()
    assert "final_response" not in update


async def test_sending_needs_confirmation():
    update = await check("gmail_send_message")

    assert update["policy_result"].needs_confirmation()
    assert "final_response" not in update


@pytest.mark.parametrize("tool_name", ["drive_delete", "made_up_tool", ""])
async def test_forbidden_or_unknown_tool_ends_the_run(tool_name):
    update = await check(tool_name)

    assert update["policy_result"].is_forbidden()
    assert update["final_response"] == FORBIDDEN_MESSAGE
    assert update["tool_calls"] == []
