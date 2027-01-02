# backend/app/api/v1/agent.py
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import AgentState, Message
from app.auth.dependencies import get_current_user
from app.database.session import get_db, get_session_factory
from app.models.agent import RunRequest, RunResponse
from app.models.user import User
from app.services.conversation_service import (
    ConversationNotFoundError,
    get_conversation,
)
from app.services.run_service import RunNotFoundError, RunService, get_run
from app.utils.sse import SSE_HEADERS, stream_queue


router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/runs")
async def create_run(
    request: RunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    session_factory=Depends(get_session_factory),
) -> StreamingResponse:
    """Start an agent run and stream its events (ARCHITECTURE.md section 13)."""
    if request.conversation_id is not None:
        # Checked here too: once the stream has started it's too late for a 404
        try:
            await get_conversation(db, user.id, request.conversation_id)
        except ConversationNotFoundError as exc:
            raise HTTPException(404, "Conversation not found") from exc

    # The run has its own session. Don't hold on to this one for the whole stream.
    await db.commit()

    events = RunService(session_factory).start(
        AgentState(
            user_id=user.id,
            conversation_id=request.conversation_id,
            messages=[Message(role="user", content=request.message)],
            current_context=request.context and request.context.model_dump(),
        )
    )

    return StreamingResponse(
        stream_queue(events),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/runs/{run_id}")
async def read_run(
    run_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RunResponse:
    """Return where a run is at, for a frontend that lost its stream."""
    try:
        return await get_run(db, user.id, run_id)
    except RunNotFoundError as exc:
        raise HTTPException(404, "Run not found") from exc
