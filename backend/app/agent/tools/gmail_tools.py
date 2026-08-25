# backend/app/agent/tools/gmail_tools.py
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.google.gmail import (
    search as gmail_search,
    get as gmail_get,
    create_draft as gmail_create_draft,
    send_draft as gmail_send_draft,
    send_message as gmail_send_message,
)


# -------------------------------------------------------------------------
# Argument schemas
# -------------------------------------------------------------------------

class GmailSearchArgs(BaseModel):
    query: str = Field(description="Gmail search query (supports from:, to:, subject:, etc.)")
    max_results: int = Field(default=10, description="Maximum number of results to return", ge=1, le=100)


class GmailGetArgs(BaseModel):
    message_id: str = Field(description="The ID of the Gmail message to retrieve")
    format: str = Field(default="full", description="Format: full, metadata, minimal, or raw")


class GmailCreateDraftArgs(BaseModel):
    to: str = Field(description="Recipient email address")
    subject: str = Field(description="Email subject line")
    body: str = Field(description="Email body content")
    cc: Optional[str] = Field(default=None, description="CC recipient(s), comma-separated if multiple")
    bcc: Optional[str] = Field(default=None, description="BCC recipient(s), comma-separated if multiple")
    is_html: bool = Field(default=False, description="Set to True if body contains HTML")


class GmailSendDraftArgs(BaseModel):
    draft_id: str = Field(description="The ID of the draft to send")


class GmailSendMessageArgs(BaseModel):
    to: str = Field(description="Recipient email address")
    subject: str = Field(description="Email subject line")
    body: str = Field(description="Email body content")
    cc: Optional[str] = Field(default=None, description="CC recipient(s), comma-separated if multiple")
    bcc: Optional[str] = Field(default=None, description="BCC recipient(s), comma-separated if multiple")
    is_html: bool = Field(default=False, description="Set to True if body contains HTML")


# -------------------------------------------------------------------------
# Tool implementations
# -------------------------------------------------------------------------

async def gmail_search_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Search Gmail messages matching a query."""
    validated = GmailSearchArgs(**args)
    return await gmail_search(db, user_id, validated.query, validated.max_results)


async def gmail_get_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch a full Gmail message by ID."""
    validated = GmailGetArgs(**args)
    return await gmail_get(db, user_id, validated.message_id, validated.format)


async def gmail_create_draft_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Create a draft email in the user's Gmail."""
    validated = GmailCreateDraftArgs(**args)
    return await gmail_create_draft(
        db,
        user_id,
        validated.to,
        validated.subject,
        validated.body,
        validated.cc,
        validated.bcc,
        validated.is_html,
    )


async def gmail_send_draft_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Send an existing draft."""
    validated = GmailSendDraftArgs(**args)
    return await gmail_send_draft(db, user_id, validated.draft_id)


async def gmail_send_message_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Send an email directly. This tool requires user confirmation (enforced by policy_check)."""
    validated = GmailSendMessageArgs(**args)
    return await gmail_send_message(
        db,
        user_id,
        validated.to,
        validated.subject,
        validated.body,
        validated.cc,
        validated.bcc,
        validated.is_html,
    )


# -------------------------------------------------------------------------
# LLM tool definitions
# -------------------------------------------------------------------------

def _make_llm_tool_def(name: str, description: str, args_model: BaseModel) -> Dict[str, Any]:
    schema = args_model.model_json_schema()
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": schema.get("properties", {}),
                "required": schema.get("required", []),
            },
        },
    }


GMAIL_SEARCH_TOOL_DEF = _make_llm_tool_def(
    name="gmail_search",
    description="Search Gmail messages using a query. Returns a list of message IDs and thread IDs.",
    args_model=GmailSearchArgs,
)

GMAIL_GET_TOOL_DEF = _make_llm_tool_def(
    name="gmail_get",
    description="Fetch a full Gmail message by ID. Returns the full message object.",
    args_model=GmailGetArgs,
)

GMAIL_CREATE_DRAFT_TOOL_DEF = _make_llm_tool_def(
    name="gmail_create_draft",
    description="Create a draft email in Gmail. Use this before sending to allow the user to review.",
    args_model=GmailCreateDraftArgs,
)

GMAIL_SEND_DRAFT_TOOL_DEF = _make_llm_tool_def(
    name="gmail_send_draft",
    description="Send an existing draft by its ID. This is the final step after draft creation.",
    args_model=GmailSendDraftArgs,
)

GMAIL_SEND_MESSAGE_TOOL_DEF = _make_llm_tool_def(
    name="gmail_send_message",
    description="Send an email directly. This tool requires user confirmation (policy_check will enforce it).",
    args_model=GmailSendMessageArgs,
)


# -------------------------------------------------------------------------
# Registry mapping
# -------------------------------------------------------------------------

GMAIL_TOOLS = {
    "gmail_search": {
        "implementation": gmail_search_tool,
        "definition": GMAIL_SEARCH_TOOL_DEF,
    },
    "gmail_get": {
        "implementation": gmail_get_tool,
        "definition": GMAIL_GET_TOOL_DEF,
    },
    "gmail_create_draft": {
        "implementation": gmail_create_draft_tool,
        "definition": GMAIL_CREATE_DRAFT_TOOL_DEF,
    },
    "gmail_send_draft": {
        "implementation": gmail_send_draft_tool,
        "definition": GMAIL_SEND_DRAFT_TOOL_DEF,
    },
    "gmail_send_message": {
        "implementation": gmail_send_message_tool,
        "definition": GMAIL_SEND_MESSAGE_TOOL_DEF,
    },
}