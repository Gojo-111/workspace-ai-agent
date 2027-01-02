# backend/app/agent/nodes/tool_executor.py
import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

from langgraph.runtime import Runtime
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext
from app.agent.errors import (
    describe_type,
    friendly_tool_error,
    http_status,
    is_temporary,
)
from app.agent.events import EventType, RunEvent
from app.agent.limits import MAX_VALIDATION_RETRIES
from app.agent.state import AgentState, ToolCall, tool_message
from app.agent.tools.registry import get_tool_implementation
from app.models.workflow import Workflow


# Seconds to wait before each retry of a temporary Google failure
NETWORK_RETRY_DELAYS = (1.0, 3.0)

# After a timeout or a 5xx we can't know whether the email went out. Trying again
# could send it twice, so these are only retried when Google refused the request.
SEND_TOOLS = {"gmail_send_message"}


def _should_retry(tool_name: str, exc: Exception) -> bool:
    if tool_name in SEND_TOOLS:
        return http_status(exc) == 429

    return is_temporary(exc)


INVALID_ARGUMENTS_MESSAGE = (
    "I wasn't able to safely complete that. Could you try giving me more details?"
)


def _describe_invalid_arguments(exc: ValidationError) -> str:
    """List what's wrong with each argument, so the LLM can fix it."""
    return "Invalid arguments. " + "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors()
    )


async def _run_tool(db: AsyncSession, user_id: UUID, tool_call: ToolCall) -> Any:
    """Run a tool, retrying temporary failures. Raises the last error."""
    implementation = get_tool_implementation(tool_call.name)

    for delay in NETWORK_RETRY_DELAYS:
        try:
            return await implementation(db, user_id, tool_call.arguments)
        except Exception as exc:
            if not _should_retry(tool_call.name, exc):
                raise
        await asyncio.sleep(delay)

    return await implementation(db, user_id, tool_call.arguments)


async def _save_step(
    db: AsyncSession,
    workflow_id: UUID,
    tool_call: ToolCall,
    result: Any = None,
    error: Optional[str] = None,
    error_type: Optional[str] = None,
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
            "error_type": error_type,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        },
    ]
    await db.commit()


FAILED: Dict[str, Any] = {"status": "failed", "result": None}


async def _execute(
    state: AgentState,
    db: AsyncSession,
    tool_call: ToolCall,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Execute the tool call that was cleared by policy_check or by the user.

    The result goes back to the agent as a message. So do invalid arguments, a
    limited number of times. Any other error ends the run.

    Returns the state update, and the outcome to show in the frontend.
    """
    try:
        result = await _run_tool(db, state.user_id, tool_call)
    except ValidationError as exc:
        problem = _describe_invalid_arguments(exc)
        await _save_step(
            db,
            state.workflow_id,
            tool_call,
            error=problem,
            error_type=describe_type(exc),
        )

        if state.validation_failures >= MAX_VALIDATION_RETRIES:
            return {
                "tool_calls": [],
                "error": problem,
                "final_response": INVALID_ARGUMENTS_MESSAGE,
            }, FAILED

        return {
            "tool_calls": [],
            "validation_failures": state.validation_failures + 1,
            "messages": [
                *state.messages,
                tool_message(tool_call.id, {"error": problem}),
            ],
        }, FAILED
    except Exception as exc:
        await _save_step(
            db,
            state.workflow_id,
            tool_call,
            error=str(exc),
            error_type=describe_type(exc),
        )
        return {
            "tool_calls": [],
            "error": str(exc),
            "final_response": friendly_tool_error(tool_call.name, exc),
        }, FAILED

    # Google can return values that JSON can't store, like dates
    result = json.loads(json.dumps(result, default=str))
    await _save_step(db, state.workflow_id, tool_call, result=result)

    return {
        "tool_calls": [],
        "validation_failures": 0,
        "messages": [*state.messages, tool_message(tool_call.id, result)],
    }, {"status": "completed", "result": result}


async def tool_executor_node(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """Execute the cleared tool call, and tell the frontend before and after."""
    tool_call = state.tool_calls[0]
    label = {"id": tool_call.id, "tool": tool_call.name}

    runtime.stream_writer(
        RunEvent(EventType.TOOL_STARTED, {**label, "arguments": tool_call.arguments})
    )

    update, outcome = await _execute(state, runtime.context.db, tool_call)

    runtime.stream_writer(RunEvent(EventType.TOOL_COMPLETED, {**label, **outcome}))

    return update
