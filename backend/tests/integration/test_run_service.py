# backend/tests/integration/test_run_service.py
import logging
from unittest.mock import AsyncMock

import pytest

from app.agent.runs import INTERRUPTED_MESSAGE
from app.agent.state import AgentState, Message
from app.models.workflow import Workflow, WorkflowStatus
from app.services.run_service import RunService
from fakes import answer, call


@pytest.fixture
async def start(session_factory, user_factory):
    user = await user_factory()

    def start_run():
        state = AgentState(
            user_id=user.id, messages=[Message(role="user", content="Hi")]
        )
        return RunService(session_factory).start(state)

    return start_run


async def read_all(queue) -> list:
    events = []
    while (event := await queue.get()) is not None:
        events.append(event)
    return events


async def test_events_arrive_in_order_and_then_stop(llm, start):
    llm.side_effect = [answer("Hello")]

    events = await read_all(start())

    assert [e.type for e in events] == ["run.started", "message.delta", "run.completed"]


async def test_a_crash_is_reported_and_closes_the_run(
    db_session, llm, start, monkeypatch, caplog
):
    """Something no node expects, like the database failing halfway."""
    monkeypatch.setattr(
        "app.agent.nodes.tool_executor._save_step",
        AsyncMock(side_effect=RuntimeError("SECRET document text")),
    )
    monkeypatch.setattr(
        "app.agent.nodes.tool_executor._run_tool", AsyncMock(return_value=[])
    )
    llm.side_effect = [call("drive_search", query="resume")]

    with caplog.at_level(logging.ERROR):
        events = await read_all(start())

    assert events[-1].type == "run.error"
    assert events[-1].data["message"] == INTERRUPTED_MESSAGE
    assert "RuntimeError" in caplog.text
    assert "SECRET" not in caplog.text + str(events)

    workflow = await db_session.get(Workflow, events[0].data["run_id"])
    assert workflow.status == WorkflowStatus.FAILED
