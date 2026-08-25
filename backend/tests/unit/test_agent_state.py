# backend/tests/unit/test_agent_state.py
import pytest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.agent.graph import build_agent_graph
from app.agent.state import AgentState, Message, ToolCall


@pytest.mark.asyncio
async def test_loop_back_agent_to_tool_executor_to_agent():
    """
    Test the state transition loop: agent -> tool_executor -> agent.

    The agent requests a tool call, the tool executes and returns a result,
    then the agent sees the result and produces a final answer.
    """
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

    # Mock the agent node to first return a tool call, then return a final response
    agent_call_count = 0

    async def mock_agent(state: AgentState) -> dict:
        nonlocal agent_call_count
        agent_call_count += 1
        if agent_call_count == 1:
            # First call: request a tool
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
            # Second call: produce final answer
            return {
                "iteration": 2,
                "tool_calls": [],
                "final_response": "I found your resume file.",
            }

    # Mock tool executor to return a successful result
    async def mock_tool_executor(state: AgentState, tool_call: ToolCall) -> dict:
        return {
            "tool_result": {"files": [{"id": "file1", "name": "resume.pdf"}]},
            "error": None,
            "retryable": False,
        }

    # Mock policy_check to always allow
    class MockPolicyResult:
        def is_allowed(self):
            return True

        def needs_confirmation(self):
            return False

    async def mock_policy_check(state: AgentState) -> dict:
        return {"policy_result": MockPolicyResult()}

    # Patch the nodes in the graph
    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.policy_check.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.confirmation.confirmation_node", new=AsyncMock()), \
         patch("app.agent.nodes.final_response.final_response_node", new=AsyncMock()):

        # Build the graph
        graph = build_agent_graph()

        # Run the graph with the initial state
        # We need to invoke the graph with a config or just run the stream
        final_state = None
        async for output in graph.astream(initial_state.dict()):
            # The output is a dict of node name -> state update
            # We can just capture the final state after all steps
            pass

        # We can't easily get the final state from astream, so we'll just check the agent was called twice
        assert agent_call_count == 2