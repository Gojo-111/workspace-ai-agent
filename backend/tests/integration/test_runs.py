# backend/tests/integration/test_runs.py
from datetime import datetime, timedelta, timezone

import pytest

from app.agent.runs import ABANDONED_AFTER, fail_abandoned_runs, fail_run
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.workflow import Workflow, WorkflowStatus


@pytest.fixture
async def make_run(db_session, user_factory):
    user = await user_factory()
    conversation = Conversation(user_id=user.id, title="Test")
    db_session.add(conversation)
    await db_session.flush()

    async def create(status: WorkflowStatus, age: timedelta = timedelta()) -> Workflow:
        workflow = Workflow(
            user_id=user.id,
            conversation_id=conversation.id,
            status=status,
            steps=[{"id": "a", "tool": "docs_get", "result": {"content": "SECRET"}}],
            updated_at=datetime.now(timezone.utc) - age,
        )
        db_session.add(workflow)
        await db_session.commit()
        return workflow

    return create


OLD = ABANDONED_AFTER + timedelta(minutes=1)


async def test_failed_run_is_closed_and_stripped(db_session, make_run):
    workflow = await make_run(WorkflowStatus.RUNNING)

    await fail_run(db_session, workflow.id)

    assert workflow.status == WorkflowStatus.FAILED
    assert "SECRET" not in str(workflow.steps)
    assert await db_session.get(Message, workflow.response_message_id) is not None


async def test_a_run_that_already_ended_is_not_changed(db_session, make_run):
    workflow = await make_run(WorkflowStatus.COMPLETED)

    await fail_run(db_session, workflow.id)

    assert workflow.status == WorkflowStatus.COMPLETED


async def test_abandoned_runs_are_closed(db_session, make_run):
    abandoned = await make_run(WorkflowStatus.RUNNING, age=OLD)
    active = await make_run(WorkflowStatus.RUNNING)
    paused = await make_run(WorkflowStatus.AWAITING_APPROVAL, age=OLD)

    assert await fail_abandoned_runs(db_session) == 1

    assert abandoned.status == WorkflowStatus.FAILED
    assert active.status == WorkflowStatus.RUNNING
    assert paused.status == WorkflowStatus.AWAITING_APPROVAL
