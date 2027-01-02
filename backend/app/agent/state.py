# backend/app/agent/state.py
import json
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.agent.policy_check import PolicyResult
from app.models.workflow import WorkflowStatus


class ToolCall(BaseModel):
    """A tool call requested by the agent."""
    id: str
    name: str
    arguments: Dict[str, Any]


class Message(BaseModel):
    """
    A single message the LLM sees.

    Only "user" and "assistant" text is saved to the messages table. Tool calls
    and "tool" results only exist for the duration of a run, so the LLM can see
    what it already did.
    """
    role: str  # "user", "assistant" or "tool"
    content: str
    tool_calls: List[ToolCall] = Field(default_factory=list)  # assistant only
    tool_call_id: Optional[str] = None  # tool only


def tool_message(tool_call_id: str, payload: Any) -> Message:
    """Build the message that tells the LLM what a tool call returned."""
    return Message(
        role="tool",
        content=json.dumps(payload, default=str),
        tool_call_id=tool_call_id,
    )


class AgentState(BaseModel):
    """State passed through the LangGraph agent nodes."""
    user_id: UUID
    conversation_id: Optional[UUID] = None  # None starts a new conversation
    workflow_id: Optional[UUID] = None  # None starts a new run
    messages: List[Message] = Field(default_factory=list)
    current_context: Optional[Dict[str, Any]] = None
    tool_calls: List[ToolCall] = Field(default_factory=list)
    policy_result: Optional[PolicyResult] = None
    pending_action: Optional[Dict[str, Any]] = None
    confirmation_status: Optional[str] = None  # "pending", "approved", "rejected"
    validation_failures: int = 0  # tool calls in a row with invalid arguments
    error: Optional[str] = None  # internal detail, never shown to the user
    final_response: Optional[str] = None
    status: Optional[WorkflowStatus] = None  # how the run ended, set by final_response
    iteration: int = 0  # tool calls requested so far
