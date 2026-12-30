# backend/tests/unit/test_agent_graph.py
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
    async def mock_agent(state):
        return {
            "iteration": 1,
            "tool_calls": [],
            "final_response": "Your resume is in the Documents folder.",
        }

    async def mock_final_response(state):
        return {"final_response": state.final_response}

    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.model_dump()):
            for node_name, updates in output.items():
                if updates and "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert final_state["final_response"] == "Your resume is in the Documents folder."


@pytest.mark.asyncio
async def test_multi_tool_chain(initial_state):
    tool_call_count = 0

    async def mock_agent(state):
        nonlocal tool_call_count
        tool_call_count += 1
        if tool_call_count == 1:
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

    async def mock_policy_check_node(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_tool_executor(db, state, tool_call):
        if tool_call.name == "drive_search":
            return {"tool_result": {"files": [{"id": "file123", "name": "resume.pdf"}]}}
        elif tool_call.name == "drive_get_file":
            return {"tool_result": {"id": "file123", "name": "resume.pdf"}}
        return {"tool_result": {}}

    async def mock_final_response(state):
        return {"final_response": state.final_response}

    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check_node.policy_check_node", side_effect=mock_policy_check_node), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider):

        graph = build_agent_graph()
        async for output in graph.astream(initial_state.model_dump()):
            pass

        assert tool_call_count == 3


@pytest.mark.asyncio
async def test_confirmation_pause(initial_state):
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

    async def mock_policy_check_node(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_confirmation(state):
        return {"confirmation_status": "pending", "pending_action": state.pending_action}

    async def mock_final_response(state):
        return {"final_response": "Action was rejected."}

    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check_node.policy_check_node", side_effect=mock_policy_check_node), \
         patch("app.agent.nodes.confirmation.confirmation_node", side_effect=mock_confirmation), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.model_dump()):
            for node_name, updates in output.items():
                if updates and node_name == "confirmation":
                    assert updates["confirmation_status"] == "pending"
                if updates and "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "rejected" in final_state["final_response"].lower()


@pytest.mark.asyncio
async def test_injection_scenario(initial_state):
    class MockPolicyResult:
        def is_allowed(self):
            return False
        def needs_confirmation(self):
            return False

    async def mock_agent(state):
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

    async def mock_policy_check_node(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_final_response(state):
        return {"final_response": "I cannot perform that action. Tool 'gmail_send_message' is forbidden."}

    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check_node.policy_check_node", side_effect=mock_policy_check_node), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.model_dump()):
            for node_name, updates in output.items():
                if updates and "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "cannot perform" in final_state["final_response"].lower() or "forbidden" in final_state["final_response"].lower()


@pytest.mark.asyncio
async def test_iteration_cap(initial_state):
    call_count = 0

    async def mock_agent(state):
        nonlocal call_count
        call_count += 1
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

    async def mock_policy_check_node(state):
        return {"policy_result": MockPolicyResult()}

    async def mock_tool_executor(db, state, tool_call):
        return {"tool_result": {"result": "ok"}}

    async def mock_final_response(state):
        return {"final_response": state.final_response}

    mock_provider = AsyncMock()
    mock_provider.generate.return_value = {"content": "dummy"}

    with patch("app.agent.nodes.agent.agent_node", side_effect=mock_agent), \
         patch("app.agent.nodes.policy_check_node.policy_check_node", side_effect=mock_policy_check_node), \
         patch("app.agent.nodes.tool_executor.tool_executor_node", side_effect=mock_tool_executor), \
         patch("app.agent.nodes.final_response.final_response_node", side_effect=mock_final_response), \
         patch("app.agent.graph.load_context", new=AsyncMock(return_value={})), \
         patch("app.agent.nodes.agent.get_provider", return_value=mock_provider), \
         patch("app.agent.graph.MAX_ITERATIONS", 3):

        graph = build_agent_graph()

        final_state = None
        async for output in graph.astream(initial_state.model_dump()):
            for node_name, updates in output.items():
                if updates and "final_response" in updates:
                    final_state = updates

        assert final_state is not None
        assert "exceeded" in final_state["final_response"].lower() or "maximum" in final_state["final_response"].lower()
        assert call_count == 3