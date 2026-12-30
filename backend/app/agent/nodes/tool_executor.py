# backend/app/agent/nodes/tool_executor.py
import asyncio
import json
from typing import Any, Dict, Optional
from uuid import UUID

from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext
from app.agent.errors import friendly_tool_error, is_temporary
from app.agent.state import AgentState, ToolCall, tool_message
from app.agent.tools.registry import get_tool_implementation
from app.models.workflow import Workflow


# Seconds to wait before each retry of a temporary Google failure
NETWORK_RETRY_DELAYS = (1.0, 3.0)


async def _run_tool(db: AsyncSession, user_id: UUID, tool_call: ToolCall) -> Any:
    """Run a tool, retrying temporary failures. Raises the last error."""
    implementation = get_tool_implementation(tool_call.name)

    for delay in NETWORK_RETRY_DELAYS:
        try:
            return await implementation(db, user_id, tool_call.arguments)
        except Exception as exc:
            if not is_temporary(exc):
                raise
        await asyncio.sleep(delay)

    return await implementation(db, user_id, tool_call.arguments)


async def _save_step(
    db: AsyncSession,
    workflow_id: UUID,
    tool_call: ToolCall,
    result: Any = None,
    error: Optional[str] = None,
) -> None:
    """Add this tool call to the run's history in workflows.steps."""
    workflow = await db.get(Workflow, workflow_id)

    # A new list, not append(): SQLAlchemy doesn't notice changes inside JSON
    workflow.steps = [
        *workflow.steps,
        {
            "id": tool_call.id,
            "tool": tool_call.name,
            "arguments": tool_call.arguments,
            "status": "failed" if error else "completed",
            "result": result,
            "error": error,
        },
    ]
    await db.commit()


async def tool_executor_node(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """
    Execute the tool call that was cleared by policy_check or by the user.

    The result goes back to the agent as a message. An error that can't be
    recovered from ends the run.
    """
    db = runtime.context.db
    tool_call = state.tool_calls[0]

    try:
        result = await _run_tool(db, state.user_id, tool_call)
    except Exception as exc:
        await _save_step(db, state.workflow_id, tool_call, error=str(exc))
        return {
            "tool_calls": [],
            "error": str(exc),
            "final_response": friendly_tool_error(tool_call.name, exc),
        }

    # Google can return values that JSON can't store, like dates
    result = json.loads(json.dumps(result, default=str))
    await _save_step(db, state.workflow_id, tool_call, result=result)

    return {
        "tool_calls": [],
        "messages": [*state.messages, tool_message(tool_call.id, result)],
    }
