# backend/app/agent/nodes/tool_executor.py
import asyncio
from typing import Any, Dict, List
from uuid import UUID

from googleapiclient.errors import HttpError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tools.registry import get_tool_implementation
from app.agent.state import AgentState, ToolCall
from app.models.workflow import Workflow


# Retry settings for network errors (429, 5xx)
NETWORK_RETRY_ATTEMPTS = 3
NETWORK_RETRY_DELAYS = [0.5, 1.0, 2.0, 4.0]  # exponential backoff

# Retry settings for validation errors (bad arguments)
VALIDATION_RETRY_ATTEMPTS = 2


def _is_network_error(exception: Exception) -> bool:
    """Check if an exception is a transient network or API error that should be retried."""
    if isinstance(exception, HttpError):
        status = exception.resp.status
        # Rate limit or server errors
        return status in (429, 500, 502, 503, 504)
    # Timeout or connection errors
    if isinstance(exception, (asyncio.TimeoutError, ConnectionError)):
        return True
    return False


def _is_validation_error(exception: Exception) -> bool:
    """Check if an exception is a validation error that the agent could fix."""
    return isinstance(exception, ValidationError)


async def _execute_tool_with_retry(
    tool_name: str,
    tool_args: Dict[str, Any],
    db: AsyncSession,
    user_id: UUID,
) -> Any:
    """
    Execute a tool with retries for network errors and validation errors.

    Returns the tool result or raises the last exception.
    """
    implementation = get_tool_implementation(tool_name)

    # Validation retry loop (agent can correct arguments)
    validation_attempts = 0
    while validation_attempts <= VALIDATION_RETRY_ATTEMPTS:
        try:
            # Network retry loop
            network_attempts = 0
            while network_attempts < NETWORK_RETRY_ATTEMPTS:
                try:
                    return await implementation(db, user_id, tool_args)
                except Exception as e:
                    if _is_network_error(e):
                        network_attempts += 1
                        if network_attempts >= NETWORK_RETRY_ATTEMPTS:
                            raise
                        delay = NETWORK_RETRY_DELAYS[network_attempts - 1]
                        await asyncio.sleep(delay)
                        continue
                    raise
            break  # Shouldn't reach here
        except Exception as e:
            if _is_validation_error(e) and validation_attempts < VALIDATION_RETRY_ATTEMPTS:
                validation_attempts += 1
                # Re-raise with a flag so the agent can try again
                raise ValueError(f"Validation error on tool '{tool_name}': {e}") from e
            raise

    # Should never get here
    raise RuntimeError(f"Unexpected error executing tool '{tool_name}'")


async def tool_executor_node(
    db: AsyncSession,
    state: AgentState,
    tool_call: ToolCall,
) -> Dict[str, Any]:
    """
    Execute a tool call that has been cleared by policy_check.

    Handles retries for network errors (429, 5xx) and validation errors.
    Writes the step to workflows.steps.
    """
    tool_name = tool_call.name
    tool_args = tool_call.arguments

    # Get the workflow for this run
    result = await db.execute(
        select(Workflow).where(
            Workflow.conversation_id == state.conversation_id,
        )
    )
    workflow = result.scalar_one_or_none()

    if workflow is None:
        return {
            "error": "No workflow found for this run",
            "final_response": "I encountered an error while processing your request. Please try again.",
        }

    # Record the attempt in steps
    step_entry = {
        "tool": tool_name,
        "arguments": tool_args,
        "status": "running",
        "result": None,
        "error": None,
    }

    try:
        # Execute the tool with retries
        result_data = await _execute_tool_with_retry(
            tool_name=tool_name,
            tool_args=tool_args,
            db=db,
            user_id=state.user_id,
        )

        # Update step entry with success
        step_entry["status"] = "completed"
        step_entry["result"] = result_data

        # Append to workflow steps
        if workflow.steps is None:
            workflow.steps = []
        workflow.steps.append(step_entry)
        await db.flush()

        # Return the result to the agent
        return {
            "tool_result": result_data,
            "error": None,
        }

    except Exception as e:
        # Update step entry with error
        step_entry["status"] = "failed"
        step_entry["error"] = str(e)

        if workflow.steps is None:
            workflow.steps = []
        workflow.steps.append(step_entry)
        await db.flush()

        # Decide how to handle the error based on type
        if isinstance(e, ValueError) and "Validation error" in str(e):
            # Validation error: the agent can try again with corrected args
            # We'll return a message that the agent can interpret
            return {
                "tool_result": None,
                "error": str(e),
                "retryable": True,
            }
        else:
            # Non-retryable error: stop the run
            return {
                "tool_result": None,
                "error": str(e),
                "retryable": False,
                "final_response": f"I encountered an error while using the {tool_name} tool. Please try again.",
            }