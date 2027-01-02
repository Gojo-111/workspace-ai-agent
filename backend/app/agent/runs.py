# backend/app/agent/runs.py
"""The one way a run ends, whatever the reason."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.redaction import redact_steps
from app.models.message import Message
from app.models.workflow import Workflow, WorkflowStatus


INTERRUPTED_MESSAGE = "Something went wrong and I had to stop. Please try again."

# A live run saves something at least once per step. None should take this long.
ABANDONED_AFTER = timedelta(minutes=30)


async def close_run(
    db: AsyncSession,
    workflow: Workflow,
    status: WorkflowStatus,
    response: str,
) -> None:
    """
    Save the answer to the conversation and remove everything the run had read.

    The answer may summarize a document. That's expected, it is what the user asked
    for, and conversation history is meant to be kept.
    """
    message = Message(
        conversation_id=workflow.conversation_id,
        role="assistant",
        content=response,
    )
    db.add(message)
    await db.flush()

    workflow.status = status
    workflow.steps = redact_steps(workflow.steps)
    workflow.pending_action = None
    workflow.response_message_id = message.id

    await db.commit()


async def fail_run(db: AsyncSession, run_id: UUID) -> None:
    """Close a run that broke unexpectedly. Does nothing if it already ended."""
    result = await db.execute(
        select(Workflow)
        .where(Workflow.id == run_id, Workflow.status == WorkflowStatus.RUNNING)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    workflow = result.scalar_one_or_none()

    if workflow is not None:
        await close_run(db, workflow, WorkflowStatus.FAILED, INTERRUPTED_MESSAGE)


async def fail_abandoned_runs(db: AsyncSession) -> int:
    """
    Close runs that were cut off, for example by a restart of the backend.

    Without this they would look active forever, and keep the content they had read.
    Runs waiting for approval are paused on purpose, so they are left alone.
    """
    result = await db.execute(
        select(Workflow.id).where(
            Workflow.status == WorkflowStatus.RUNNING,
            Workflow.updated_at < datetime.now(timezone.utc) - ABANDONED_AFTER,
        )
    )
    run_ids = result.scalars().all()

    for run_id in run_ids:
        await fail_run(db, run_id)

    return len(run_ids)
