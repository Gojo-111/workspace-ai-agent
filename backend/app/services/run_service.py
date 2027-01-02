# backend/app/services/run_service.py
import asyncio
import logging
from typing import Callable, Optional, Set
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext
from app.agent.errors import describe_type
from app.agent.events import EventType, RunEvent
from app.agent.graph import build_agent_graph
from app.agent.runs import INTERRUPTED_MESSAGE, fail_run
from app.agent.state import AgentState
from app.models.agent import RunResponse
from app.models.message import Message
from app.models.workflow import Workflow


logger = logging.getLogger(__name__)

agent_graph = build_agent_graph()

# What a run sends its events to. None means that there won't be any more.
EventQueue = asyncio.Queue[Optional[RunEvent]]

# asyncio only keeps weak references to tasks, so a run could vanish halfway
_running_tasks: Set[asyncio.Task] = set()


class RunNotFoundError(LookupError):
    """The run doesn't exist, was deleted, or belongs to someone else."""


async def get_run(db: AsyncSession, user_id: UUID, run_id: UUID) -> RunResponse:
    """Return the current state of one of the user's own runs."""
    result = await db.execute(
        select(Workflow, Message.content)
        .outerjoin(Message, Message.id == Workflow.response_message_id)
        .where(
            Workflow.id == run_id,
            Workflow.user_id == user_id,
            Workflow.deleted_at.is_(None),
        )
    )
    row = result.one_or_none()

    if row is None:
        raise RunNotFoundError("Run not found")

    workflow, message = row

    return RunResponse(
        run_id=workflow.id,
        conversation_id=workflow.conversation_id,
        status=workflow.status,
        steps=workflow.steps,
        pending_action=workflow.pending_action,
        message=message,
    )


class RunService:
    """Runs the agent in the background, independently of the HTTP request."""

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self.session_factory = session_factory

    def start(self, state: AgentState) -> EventQueue:
        """
        Start a run and return the queue its events will arrive in.

        The run finishes even if nobody reads the queue: closing the laptop in the
        middle of a request must not lose it.
        """
        events: EventQueue = asyncio.Queue()

        task = asyncio.create_task(self._run(state, events))
        _running_tasks.add(task)
        task.add_done_callback(_running_tasks.discard)

        return events

    async def _run(self, state: AgentState, events: EventQueue) -> None:
        run_id: Optional[UUID] = None

        try:
            async with self.session_factory() as db:
                async for event in agent_graph.astream(
                    state,
                    context=AgentContext(db=db),
                    stream_mode="custom",
                ):
                    run_id = event.data.get("run_id", run_id)
                    events.put_nowait(event)
        except Exception as exc:
            # Not the message or the traceback: they can contain document content
            logger.error("Run %s crashed: %s", run_id, describe_type(exc))
            await self._close_crashed_run(run_id)
            events.put_nowait(
                RunEvent(
                    EventType.RUN_ERROR,
                    {
                        "run_id": run_id,
                        "status": "failed",
                        "message": INTERRUPTED_MESSAGE,
                    },
                )
            )
        finally:
            events.put_nowait(None)

    async def _close_crashed_run(self, run_id: Optional[UUID]) -> None:
        if run_id is None:
            return

        try:
            # A new session, the crash may have left the other one unusable
            async with self.session_factory() as db:
                await fail_run(db, run_id)
        except Exception as exc:
            # The cleanup of abandoned runs will get it later
            logger.error("Could not close run %s: %s", run_id, describe_type(exc))
