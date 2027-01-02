# backend/app/models/agent.py
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models.workflow import WorkflowStatus


MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)
]
ShortText = Annotated[str, StringConstraints(max_length=500)]
Url = Annotated[str, StringConstraints(max_length=2_000)]


class RunContext(BaseModel):
    """What the user has open, as seen by the extension's content script."""

    application: ShortText | None = None
    document_id: ShortText | None = None
    sheet_id: ShortText | None = None
    email_id: ShortText | None = None
    title: ShortText | None = None
    url: Url | None = None


class RunRequest(BaseModel):
    message: MessageText
    conversation_id: UUID | None = None  # None starts a new conversation
    context: RunContext | None = None


class RunStep(BaseModel):
    """One tool call. Its content isn't included, the stream already showed it."""

    id: str
    tool: str
    status: str
    finished_at: datetime


class PendingAction(BaseModel):
    """The exact action waiting for the user's approval."""

    id: UUID
    tool: str
    arguments: dict[str, Any]


class RunResponse(BaseModel):
    run_id: UUID
    conversation_id: UUID
    status: WorkflowStatus
    steps: list[RunStep]
    pending_action: PendingAction | None
    message: str | None  # the final answer, None until the run has ended
