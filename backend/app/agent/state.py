# backend/app/agent/state.py
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Message(BaseModel):
    """A single message in the conversation."""
    role: str  # "user" or "assistant"
    content: str


class ToolCall(BaseModel):
    """A tool call requested by the agent."""
    id: str
    name: str
    arguments: Dict[str, Any]


class AgentState(BaseModel):
    """State passed through the LangGraph agent nodes."""
    user_id: UUID
    conversation_id: UUID
    messages: List[Message] = Field(default_factory=list)
    current_context: Optional[Dict[str, Any]] = None
    tool_calls: List[ToolCall] = Field(default_factory=list)
    pending_action: Optional[Dict[str, Any]] = None
    confirmation_status: Optional[str] = None  # "pending", "approved", "rejected"
    error: Optional[str] = None
    final_response: Optional[str] = None
    iteration: int = 0