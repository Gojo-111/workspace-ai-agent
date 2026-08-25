# backend/app/agent/nodes/load_context.py
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import AgentState, Message
from app.models.conversation import Conversation
from app.models.message import Message as MessageModel


async def load_context(
    db: AsyncSession,
    user_id: UUID,
    conversation_id: Optional[UUID],
    context_payload: Optional[Dict[str, Any]] = None,
) -> AgentState:
    """
    Gather user, session, current document/sheet/email context, and conversation
    history into the initial AgentState.

    Args:
        db: Database session.
        user_id: The user's ID.
        conversation_id: The current conversation ID. If None, creates a new conversation.
        context_payload: Optional context from the frontend content script
            (e.g., which document or email the user is currently viewing).

    Returns:
        An initialized AgentState with context and conversation history loaded.
    """
    # If no conversation_id, create a new conversation
    if conversation_id is None:
        conversation = Conversation(
            user_id=user_id,
            title="New Conversation",
        )
        db.add(conversation)
        await db.flush()
        conversation_id = conversation.id

    # Load existing messages for this conversation
    result = await db.execute(
        select(MessageModel)
        .where(MessageModel.conversation_id == conversation_id)
        .order_by(MessageModel.created_at)
    )
    db_messages = result.scalars().all()

    # Convert to state Message objects
    messages: List[Message] = []
    for msg in db_messages:
        messages.append(Message(
            role=msg.role,
            content=msg.content,
        ))

    # Build the current_context from the payload
    current_context: Dict[str, Any] = {}
    if context_payload:
        # The frontend sends what the user currently has open
        # Example: {"application": "docs", "document_id": "abc123", "title": "My Doc"}
        current_context = {
            "application": context_payload.get("application"),
            "document_id": context_payload.get("document_id"),
            "sheet_id": context_payload.get("sheet_id"),
            "email_id": context_payload.get("email_id"),
            "title": context_payload.get("title"),
            "url": context_payload.get("url"),
            # Any additional context the frontend provides
            **context_payload,
        }
        # Remove None values for cleaner state
        current_context = {k: v for k, v in current_context.items() if v is not None}

    return AgentState(
        user_id=user_id,
        conversation_id=conversation_id,
        messages=messages,
        current_context=current_context if current_context else None,
        tool_calls=[],
        pending_action=None,
        confirmation_status=None,
        error=None,
        final_response=None,
        iteration=0,
    )