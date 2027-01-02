# backend/app/agent/events.py
"""
What a run tells the frontend while it's working (ARCHITECTURE.md section 13).

Nodes send these through LangGraph's stream writer, always after the change they
describe is saved.
"""
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Dict


class EventType(StrEnum):
    RUN_STARTED = "run.started"
    MESSAGE_DELTA = "message.delta"
    TOOL_STARTED = "tool.started"
    TOOL_COMPLETED = "tool.completed"
    CONFIRMATION_REQUIRED = "confirmation.required"
    RUN_COMPLETED = "run.completed"
    RUN_ERROR = "run.error"


@dataclass(frozen=True)
class RunEvent:
    type: EventType
    data: Dict[str, Any] = field(default_factory=dict)

    def to_sse(self) -> str:
        """
        Format as a Server-Sent Event.

        JSON escapes line breaks, so a document can't end the event early and fake
        another one.
        """
        return f"event: {self.type}\ndata: {json.dumps(self.data, default=str)}\n\n"
