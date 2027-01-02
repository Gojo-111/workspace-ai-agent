# backend/tests/integration/test_load_context.py
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.agent.nodes.load_context import load_context
from app.agent.state import AgentState, Message
from app.models.conversation import Conversation
from app.models.message import Message as MessageModel
from app.models.workflow import Workflow, WorkflowStatus
from app.services.conversation_service import ConversationNotFoundError


async def test_new_run_creates_conversation_workflow_and_message(
    db_session, runtime, user_factory
):
    user = await user_factory()

    update = await load_context(
        AgentState(user_id=user.id, messages=[Message(role="user", content="Hi")]),
        runtime,
    )

    workflow = await db_session.get(Workflow, update["workflow_id"])
    assert workflow.status == WorkflowStatus.RUNNING
    assert workflow.conversation_id == update["conversation_id"]

    saved = (await db_session.execute(select(MessageModel))).scalars().all()
    assert [(m.role, m.content) for m in saved] == [("user", "Hi")]


async def test_history_comes_before_the_new_message(db_session, runtime, user_factory):
    user = await user_factory()
    conversation = Conversation(user_id=user.id, title="Budget")
    db_session.add(conversation)
    await db_session.flush()
    db_session.add(
        MessageModel(conversation_id=conversation.id, role="user", content="Earlier")
    )
    await db_session.flush()

    update = await load_context(
        AgentState(
            user_id=user.id,
            conversation_id=conversation.id,
            messages=[Message(role="user", content="Now")],
        ),
        runtime,
    )

    assert [m.content for m in update["messages"]] == ["Earlier", "Now"]


async def test_cannot_use_someone_elses_conversation(db_session, runtime, user_factory):
    owner = await user_factory(email="owner@example.com")
    intruder = await user_factory(email="intruder@example.com")
    conversation = Conversation(user_id=owner.id, title="Private")
    db_session.add(conversation)
    await db_session.flush()

    with pytest.raises(ConversationNotFoundError):
        await load_context(
            AgentState(user_id=intruder.id, conversation_id=conversation.id), runtime
        )


async def test_cannot_use_a_deleted_conversation(db_session, runtime, user_factory):
    user = await user_factory()
    conversation = Conversation(
        user_id=user.id, title="Gone", deleted_at=datetime.now(timezone.utc)
    )
    db_session.add(conversation)
    await db_session.flush()

    with pytest.raises(ConversationNotFoundError):
        await load_context(
            AgentState(user_id=user.id, conversation_id=conversation.id), runtime
        )


async def test_unknown_context_fields_are_dropped(runtime, user_factory):
    user = await user_factory()

    update = await load_context(
        AgentState(
            user_id=user.id,
            current_context={
                "application": "docs",
                "document_id": "abc",
                "title": None,
                "user_id": "someone-else",
            },
        ),
        runtime,
    )

    assert update["current_context"] == {"application": "docs", "document_id": "abc"}
