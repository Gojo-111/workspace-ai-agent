# backend/app/agent/nodes/confirmation.py
from typing import Any, Dict

from langgraph.runtime import Runtime

from app.agent.context import AgentContext
from app.agent.events import EventType, RunEvent
from app.agent.state import AgentState
from app.models.workflow import Workflow, WorkflowStatus


async def confirmation_node(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """
    Save the action that needs approval, then let the graph stop.

    Nothing waits in memory: the exact tool call is committed to the workflows
    row, so it survives a restart. It only runs once the user approves it.
    """
    db = runtime.context.db
    tool_call = state.tool_calls[0]

    pending_action = {
        "id": tool_call.id,
        "tool": tool_call.name,
        "arguments": tool_call.arguments,
    }

    workflow = await db.get(Workflow, state.workflow_id)
    workflow.pending_action = pending_action
    workflow.status = WorkflowStatus.AWAITING_APPROVAL
    await db.commit()

    # The literal action, not a description of it (SECURITY.md section 9)
    runtime.stream_writer(
        RunEvent(
            EventType.CONFIRMATION_REQUIRED,
            {
                "run_id": workflow.id,
                "tool": tool_call.name,
                "arguments": tool_call.arguments,
            },
        )
    )

    return {
        "tool_calls": [],
        "pending_action": pending_action,
        "confirmation_status": "pending",
    }
