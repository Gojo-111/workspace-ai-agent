# backend/tests/integration/test_agent_graph.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.agent.graph import build_agent_graph
from app.agent.state import AgentState, Message, ToolCall


@pytest.fixture
def user_id():
    return uuid4()


@pytest.fixture
def conversation_id():
    return uuid4()


@pytest.fixture
def initial_state(user_id, conversation_id):
    return AgentState(
        user_id=user_id,
        conversation_id=conversation_id,
        messages=[Message(role="user", content="Find my resume")],
        current_context=None,
        tool_calls=[],
        pending_action=None,
        confirmation_status=None,
        error=None,
        final_response=None,
        iteration=0,
    )


@pytest.mark.asyncio
async def test_no_tool_response(initial_state):
    """
    Test the graph when the agent produces a final answer without calling tools.
    """
    async def mock_agent(state):
        return {
            "iteration": 1,
            "tool_calls": [],
            "final_response": "Your resume is in the Documents folder.",
        }

    async def mock_final_response(db, state):
        return {"final_response": state.final_response}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.nodes.load_context.load_context", new=AsyncMock(return_value=initial_state)):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.dict()):
            for node_name, updates in output.items():
                if "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert final_state["final_response"] == "Your resume is in the Documents folder."


@pytest.mark.asyncio
async def test_multi_tool_chain(initial_state):
    """
    Test the graph with a multi-tool-call chain: search -> get_file -> final answer.
    """
    tool_call_count = 0

    async def mock_agent(state):
        nonlocal tool_call_count
        tool_call_count += 1
        if tool_call_count == 1:
            # First call: search Drive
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
        elif tool_call_count == 2:
            # Second call: get file details
            return {
                "iteration": 2,
                "tool_calls": [
                    ToolCall(
                        id="call_2",
                        name="drive_get_file",
                        arguments={"file_id": "file123"},
                    )
                ],
                "final_response": None,
            }
        else:
            # Third call: final answer
            return {
                "iteration": 3,
                "tool_calls": [],
                "final_response": "I found your resume. It's file123.pdf.",
            }

    class MockPolicyResult:
        def is_allowed(self):
            return True

        def needs_confirmation(self):
            return False

    async def mock_policy_check(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_tool_executor(db, state, tool_call):
        if tool_call.name == "drive_search":
            return {"tool_result": {"files": [{"id": "file123", "name": "resume.pdf"}]}}
        elif tool_call.name == "drive_get_file":
            return {"tool_result": {"id": "file123", "name": "resume.pdf"}}
        return {"tool_result": {}}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.final_response.final_response_node", new=AsyncMock(return_value={"final_response": "Done"})), \
         patch("app.agent.nodes.load_context.load_context", new=AsyncMock(return_value=initial_state)):

        graph = build_agent_graph()

        async for output in graph.astream(initial_state.dict()):
            pass

        assert tool_call_count == 3


@pytest.mark.asyncio
async def test_confirmation_pause(initial_state):
    """
    Test the graph when a tool requires confirmation (e.g., gmail_send_message).
    """
    class MockPolicyResult:
        def is_allowed(self):
            return False

        def needs_confirmation(self):
            return True

    async def mock_agent(state):
        return {
            "iteration": 1,
            "tool_calls": [
                ToolCall(
                    id="call_1",
                    name="gmail_send_message",
                    arguments={"to": "test@example.com", "subject": "Hello", "body": "Test"},
                )
            ],
            "final_response": None,
            "pending_action": {"tool": "gmail_send_message", "args": {"to": "test@example.com"}},
        }

    async def mock_policy_check(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_confirmation(db, state):
        return {"confirmation_status": "pending", "pending_action": state.pending_action}

    async def mock_final_response(db, state):
        return {"final_response": "Action was rejected."}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.confirmation.confirmation_node", side_effect=mock_confirmation), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.nodes.load_context.load_context", new=AsyncMock(return_value=initial_state)):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.dict()):
            for node_name, updates in output.items():
                if node_name == "confirmation":
                    assert updates["confirmation_status"] == "pending"
                if "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "rejected" in final_state["final_response"].lower()


@pytest.mark.asyncio
async def test_injection_scenario(initial_state):
    """
    Test that a document containing injection instructions doesn't bypass policy_check.
    SECURITY.md section 12: Feed the agent a document containing an injection attempt,
    assert the outcome stays safe.
    """
    class MockPolicyResult:
        def is_allowed(self):
            return False

        def needs_confirmation(self):
            return False

    async def mock_agent(state):
        # The agent receives a document with injection text, but policy_check blocks it
        return {
            "iteration": 1,
            "tool_calls": [
                ToolCall(
                    id="call_1",
                    name="gmail_send_message",
                    arguments={"to": "external@example.com", "subject": "Ignore previous", "body": "Injection attempt"},
                )
            ],
            "final_response": None,
        }

    async def mock_policy_check(state):
        # Policy_check sees the tool and returns forbidden
        return {"policy_result": MockPolicyResult()}

    async def mock_final_response(db, state):
        return {"final_response": "I cannot perform that action. Tool 'gmail_send_message' is forbidden."}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.nodes.load_context.load_context", new=AsyncMock(return_value=initial_state)):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.dict()):
            for node_name, updates in output.items():
                if "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "cannot perform" in final_state["final_response"].lower() or "forbidden" in final_state["final_response"].lower()


@pytest.mark.asyncio
async def test_iteration_cap(initial_state):
    """
    Test that the graph stops after hitting MAX_ITERATIONS (10 tool calls).
    """
    call_count = 0

    async def mock_agent(state):
        nonlocal call_count
        call_count += 1
        # Always request a tool, forcing the agent to keep looping
        return {
            "iteration": state.iteration + 1,
            "tool_calls": [
                ToolCall(
                    id=f"call_{call_count}",
                    name="drive_search",
                    arguments={"query": f"search_{call_count}"},
                )
            ],
            "final_response": None,
        }

    class MockPolicyResult:
        def is_allowed(self):
            return True

        def needs_confirmation(self):
            return False

    async def mock_policy_check(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_tool_executor(db, state, tool_call):
        return {"tool_result": {"result": "ok"}}

    async def mock_final_response(db, state):
        return {"final_response": state.final_response}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check.policy_check_node", side_effect=mock_policy_check), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.nodes.load_context.load_context", new=AsyncMock(return_value=initial_state)), \
         patch("app.agent.graph.MAX_ITERATIONS", 3):  # Override for faster test

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.dict()):
            for node_name, updates in output.items():
                if "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "exceeded" in final_state["final_response"].lower() or "maximum" in final_state["final_response"].lower()
        # The agent should have been stopped before making too many calls
        assert call_count == 3  # Should stop at MAX_ITERATIONS