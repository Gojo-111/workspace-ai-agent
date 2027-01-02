# backend/app/agent/nodes/final_response.py
from typing import Any, Dict

from langgraph.runtime import Runtime

from app.agent.context import AgentContext
from app.agent.events import EventType, RunEvent
from app.agent.runs import close_run
from app.agent.state import AgentState
from app.models.workflow import Workflow, WorkflowStatus


FALLBACK_MESSAGE = "I wasn't able to complete your request. Please try rephrasing it."


def _final_status(state: AgentState) -> WorkflowStatus:
    if state.confirmation_status == "rejected":
        return WorkflowStatus.REJECTED

    if state.error or not state.final_response:
        return WorkflowStatus.FAILED

    return WorkflowStatus.COMPLETED


async def final_response_node(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """
    Close out the run with the message the user will see.

    `state.error` only decides the status. It can hold internal details, so it is
    never used as the message.
    """
    db = runtime.context.db
    message = state.final_response or FALLBACK_MESSAGE

    workflow = await db.get(Workflow, state.workflow_id)
    status = _final_status(state)
    await close_run(db, workflow, status, message)

    failed = status == WorkflowStatus.FAILED
    runtime.stream_writer(
        RunEvent(
            EventType.RUN_ERROR if failed else EventType.RUN_COMPLETED,
            {"run_id": workflow.id, "status": status, "message": message},
        )
    )

    return {"final_response": message, "status": status}
