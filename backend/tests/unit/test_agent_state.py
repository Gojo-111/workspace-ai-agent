# backend/tests/unit/test_agent_state.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.agent.graph import build_agent_graph
from app.agent.state import AgentState, Message, ToolCall


@pytest.mark.asyncio
async def test_loop_back_agent_to_tool_executor_to_agent():
    user_id = uuid4()
    conversation_id = uuid4()

    initial_state = AgentState(
        user_id=user_id,
        conversation_id=conversation_id,
        messages=[Message(role="user", content="Search for my resume")],
        current_context=None,
        tool_calls=[],
        pending_action=None,
        confirmation_status=None,
        error=None,
        final_response=None,
        iteration=0,
    )

    agent_call_count = 0

    async def mock_agent(state: AgentState) -> dict:
        nonlocal agent_call_count
        agent_call_count += 1
        if agent_call_count == 1:
            return {
                "iteration": 1,
                "tool_calls": [
                    ToolCall(
                        id="call_1",
                        name="drive_search",
                        arguments={"query": "resume"},
                    )
                ],
                "final_response": None,
            }
        else:
            return {
                "iteration": 2,
                "tool_calls": [],
                "final_response": "I found your resume file.",
            }

    async def mock_tool_executor(state: AgentState, tool_call: ToolCall) -> dict:
        return {
            "tool_result": {"files": [{"id": "file1", "name": "resume.pdf"}]},
            "error": None,
            "retryable": False,
        }

    class MockPolicyResult:
        def is_allowed(self):
            return True
        def needs_confirmation(self):
            return False

    async def mock_policy_check(state: AgentState) -> dict:
        return {"policy_result": MockPolicyResult()}

    # Mock get_provider so agent_node doesn't try to connect to OpenAI
    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}
    mock_get_provider = AsyncMock(return_value=mock_provider)

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.policy_check_node.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.confirmation.confirmation_node", new=AsyncMock()), \
         patch("app.agent.nodes.final_response.final_response_node", new=AsyncMock()), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider):

        graph = build_agent_graph()

        async for output in graph.astream(initial_state.model_dump()):
            pass

        assert agent_call_count == 2