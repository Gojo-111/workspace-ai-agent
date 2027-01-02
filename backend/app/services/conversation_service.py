# backend/app/services/conversation_service.py
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation


class ConversationNotFoundError(LookupError):
    """The conversation doesn't exist, was deleted, or belongs to someone else."""


async def get_conversation(
    db: AsyncSession,
    user_id: UUID,
    conversation_id: UUID,
) -> Conversation:
    """Return one of the user's own conversations."""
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
