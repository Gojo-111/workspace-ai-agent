# backend/app/agent/nodes/final_response.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import AgentState
from app.models.workflow import Workflow


async def final_response_node(
    db: AsyncSession,
    state: AgentState,
) -> dict:
    """
    Produce the final message and close out the run.

    Marks the workflow row as completed, failed, or rejected.
    """
    # Get the workflow for this run
    result = await db.execute(
        select(Workflow).where(
            Workflow.conversation_id == state.conversation_id,
        )
    )
    workflow = result.scalar_one_or_none()

    if workflow is None:
        return {
            "error": "No workflow found for this conversation",
            "final_response": "I encountered an error while finalizing your request. Please try again.",
        }

    # Determine final status based on state
    if state.error:
        workflow.status = "failed"
        message = state.error
    elif state.confirmation_status == "rejected":
        workflow.status = "rejected"
        message = "Action was rejected by the user."
    elif state.final_response:
        workflow.status = "completed"
        message = state.final_response
    else:
        workflow.status = "failed"
        message = "The run completed but no final response was produced."

    # Clear any pending action
    workflow.pending_action = None

    await db.flush()

    # Return the final message
    return {
        "final_response": message,
    }