# backend/app/agent/nodes/final_response.py
from typing import Any, Dict

from langgraph.runtime import Runtime

from app.agent.context import AgentContext
from app.agent.state import AgentState
from app.models.message import Message as MessageModel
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
    Close out the run and save the agent's answer to the conversation.

    `state.error` only decides the status. It can hold internal details, so it is
    never used as the message.
    """
    db = runtime.context.db
    message = state.final_response or FALLBACK_MESSAGE

    workflow = await db.get(Workflow, state.workflow_id)
    workflow.status = _final_status(state)
    workflow.pending_action = None

    db.add(
        MessageModel(
            conversation_id=state.conversation_id,
            role="assistant",
            content=message,
        )
    )
    await db.commit()

    return {"final_response": message}
