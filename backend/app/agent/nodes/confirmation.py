# backend/app/agent/nodes/confirmation.py
from typing import Any, Dict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import AgentState
from app.models.workflow import Workflow


async def confirmation_node(
    db: AsyncSession,
    state: AgentState,
) -> Dict[str, Any]:
    """
    Pause the graph and wait for user approval or rejection.

    Saves the pending action to the workflows row and returns a state
    that signals the graph should wait. The user responds via the
    actions API endpoints, which resume the graph.
    """
    # Get the workflow record for this run
    result = await db.execute(
        select(Workflow).where(
            Workflow.conversation_id == state.conversation_id,
        )
    )
    workflow = result.scalar_one_or_none()

    if workflow is None:
        return {
            "error": "No workflow found for this conversation",
            "final_response": "I encountered an error while trying to save your pending action. Please try again.",
        }

    # Save the pending action to the workflow
    workflow.pending_action = state.pending_action
    workflow.status = "waiting_for_confirmation"

    await db.flush()

    # Return state indicating we're waiting for user response
    return {
        "pending_action": state.pending_action,
        "confirmation_status": "pending",
        "workflow_id": str(workflow.id),
    }