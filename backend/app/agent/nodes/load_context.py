# backend/app/agent/nodes/load_context.py
from typing import Any, Dict, List, Optional
from uuid import UUID

from langgraph.runtime import Runtime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext
from app.agent.events import EventType, RunEvent
from app.agent.state import AgentState, Message
from app.models.conversation import Conversation
from app.models.message import Message as MessageModel
from app.models.workflow import Workflow, WorkflowStatus


# What the extension may tell us about the active tab. Anything else is dropped.
CONTEXT_FIELDS = ("application", "document_id", "sheet_id", "email_id", "title", "url")


class ConversationNotFoundError(LookupError):
    """The conversation doesn't exist, was deleted, or belongs to someone else."""


async def _get_or_create_conversation(
    db: AsyncSession,
    user_id: UUID,
    conversation_id: Optional[UUID],
) -> Conversation:
    if conversation_id is None:
        conversation = Conversation(user_id=user_id, title="New Conversation")
        db.add(conversation)
        await db.flush()
        return conversation

    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        raise ConversationNotFoundError("Conversation not found")

    return conversation


async def _load_history(db: AsyncSession, conversation_id: UUID) -> List[Message]:
    result = await db.execute(
        select(MessageModel)
        .where(MessageModel.conversation_id == conversation_id)
        .order_by(MessageModel.created_at)
    )
    return [Message(role=m.role, content=m.content) for m in result.scalars()]


def _clean_context(payload: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Keep only the known, non-empty fields of what the extension sent."""
    if not payload:
        return None

    return {k: payload[k] for k in CONTEXT_FIELDS if payload.get(k)} or None


async def load_context(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """
    Prepare a run before the agent does any thinking. Never calls the LLM.

    `state.messages` holds only what the user just sent. This saves it, puts the
    conversation's history in front of it, and creates the workflows row that
    tracks this run.
    """
    db = runtime.context.db

    conversation = await _get_or_create_conversation(
        db, state.user_id, state.conversation_id
    )
    history = await _load_history(db, conversation.id)

    for message in state.messages:
        db.add(
            MessageModel(
                conversation_id=conversation.id,
                role=message.role,
                content=message.content,
            )
        )

    workflow = Workflow(
        user_id=state.user_id,
        conversation_id=conversation.id,
        status=WorkflowStatus.RUNNING,
        steps=[],
    )
    db.add(workflow)
    await db.commit()

    runtime.stream_writer(
        RunEvent(
            EventType.RUN_STARTED,
            {"run_id": workflow.id, "conversation_id": conversation.id},
        )
    )

    return {
        "conversation_id": conversation.id,
        "workflow_id": workflow.id,
        "messages": history + state.messages,
        "current_context": _clean_context(state.current_context),
    }
