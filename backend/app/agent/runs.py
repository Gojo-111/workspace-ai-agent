# backend/app/agent/runs.py
"""The one way a run ends, whatever the reason."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.redaction import redact_steps
from app.models.message import Message
from app.models.workflow import Workflow, WorkflowStatus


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
