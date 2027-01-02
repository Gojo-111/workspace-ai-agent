# backend/app/models/agent.py
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints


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
