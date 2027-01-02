# backend/tests/integration/test_tool_executor.py
import json
from unittest.mock import AsyncMock

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from app.agent.limits import MAX_VALIDATION_RETRIES
from app.agent.nodes.load_context import load_context
from app.agent.nodes.tool_executor import (
    INVALID_ARGUMENTS_MESSAGE,
    tool_executor_node,
)
from app.agent.state import AgentState, Message, ToolCall
from app.models.workflow import Workflow


def google_error(status: int) -> HttpError:
    return HttpError(Response({"status": status}), b"internal detail")


@pytest.fixture
async def make_state(runtime, user_factory):
    """Start a run and return its state with one tool call ready to execute."""
    user = await user_factory()
    state = AgentState(
        user_id=user.id, messages=[Message(role="user", content="Find my resume")]
    )
    started = state.model_copy(update=await load_context(state, runtime))

    def make(name: str = "drive_search", **arguments) -> AgentState:
        call = ToolCall(id="call_a", name=name, arguments=arguments)
        return started.model_copy(update={"tool_calls": [call]})

    return make


async def saved_steps(db_session, state) -> list:
    workflow = await db_session.get(Workflow, state.workflow_id)
    await db_session.refresh(workflow)
    return workflow.steps


async def test_result_goes_back_to_the_agent_and_into_steps(
    db_session, runtime, make_state, fake_tool
):
    files = [{"id": "f1", "name": "resume.pdf"}]
    fake_tool("drive_search", AsyncMock(return_value=files))
    state = make_state(query="resume")

    update = await tool_executor_node(state, runtime)

    message = update["messages"][-1]
    assert (message.role, message.tool_call_id) == ("tool", "call_a")
    assert json.loads(message.content) == files

    [step] = await saved_steps(db_session, state)
    assert step["tool"] == "drive_search"
    assert step["status"] == "completed"
    assert step["result"] == files


async def test_every_step_of_a_run_is_kept(db_session, runtime, make_state, fake_tool):
    fake_tool("drive_search", AsyncMock(return_value=[]))
    state = make_state(query="resume")

    await tool_executor_node(state, runtime)
    await tool_executor_node(state, runtime)

    assert len(await saved_steps(db_session, state)) == 2


async def test_temporary_failure_is_retried(runtime, make_state, fake_tool):
    tool = AsyncMock(side_effect=[google_error(503), google_error(429), []])
    fake_tool("drive_search", tool)

    update = await tool_executor_node(make_state(query="resume"), runtime)

    assert tool.call_count == 3
    assert "error" not in update


async def test_gives_up_after_three_attempts(
    db_session, runtime, make_state, fake_tool
):
    tool = AsyncMock(side_effect=google_error(503))
    fake_tool("drive_search", tool)
    state = make_state(query="resume")

    update = await tool_executor_node(state, runtime)

    assert tool.call_count == 3
    assert "couldn't reach Google Drive" in update["final_response"]
    [step] = await saved_steps(db_session, state)
    assert step["status"] == "failed"
    assert step["error_type"] == "HttpError 503"


@pytest.mark.parametrize("status", [400, 401, 403])
async def test_permanent_failure_is_not_retried(
    runtime, make_state, fake_tool, status
):
    tool = AsyncMock(side_effect=google_error(status))
    fake_tool("drive_search", tool)

    update = await tool_executor_node(make_state(query="resume"), runtime)

    assert tool.call_count == 1
    assert "internal detail" not in update["final_response"]


@pytest.mark.parametrize("error", [google_error(503), TimeoutError()])
async def test_email_is_never_sent_twice(runtime, make_state, fake_tool, error):
    """The first attempt may have worked even though we got an error back."""
    tool = AsyncMock(side_effect=error)
    fake_tool("gmail_send_message", tool)

    await tool_executor_node(make_state("gmail_send_message"), runtime)

    assert tool.call_count == 1


async def test_rate_limited_email_is_retried(runtime, make_state, fake_tool):
    tool = AsyncMock(side_effect=[google_error(429), {"message_id": "m1"}])
    fake_tool("gmail_send_message", tool)

    update = await tool_executor_node(make_state("gmail_send_message"), runtime)

    assert tool.call_count == 2
    assert "error" not in update


async def test_agent_is_told_what_was_wrong_with_its_arguments(runtime, make_state):
    """Uses the real tool: its schema must reject the call before Google is reached."""
    update = await tool_executor_node(make_state("drive_search"), runtime)

    assert "query: Field required" in update["messages"][-1].content
    assert update["validation_failures"] == 1
    assert "final_response" not in update


async def test_gives_up_on_repeated_invalid_arguments(runtime, make_state):
    state = make_state("drive_search")
    state.validation_failures = MAX_VALIDATION_RETRIES

    update = await tool_executor_node(state, runtime)

    assert update["final_response"] == INVALID_ARGUMENTS_MESSAGE


async def test_a_valid_call_resets_the_failure_count(runtime, make_state, fake_tool):
    fake_tool("drive_search", AsyncMock(return_value=[]))
    state = make_state(query="resume")
    state.validation_failures = 1

    update = await tool_executor_node(state, runtime)

    assert update["validation_failures"] == 0
