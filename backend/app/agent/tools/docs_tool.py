# backend/app/agent/tools/docs_tools.py
from typing import Any, Dict, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.google.docs import get as docs_get, create as docs_create, update as docs_update


# -------------------------------------------------------------------------
# Argument schemas
# -------------------------------------------------------------------------

class DocsGetArgs(BaseModel):
    document_id: str = Field(description="The ID of the Google Doc to retrieve")


class DocsCreateArgs(BaseModel):
    title: str = Field(description="Title of the new Google Doc")
    content: str = Field(default="", description="Initial content to insert into the document")


class DocsUpdateArgs(BaseModel):
    document_id: str = Field(description="The ID of the Google Doc to update")
    content: str = Field(description="New content to insert or replace")
    mode: Literal["append", "replace", "replace_paragraph", "insert_before_paragraph", "insert_after_paragraph"] = Field(
        default="append",
        description="Update mode: append (add at end), replace (clear and replace all), replace_paragraph (replace one paragraph), insert_before_paragraph, insert_after_paragraph"
    )
    paragraph_number: Optional[int] = Field(
        default=None,
        description="Required for replace_paragraph, insert_before_paragraph, insert_after_paragraph modes. Paragraph number from docs.get response."
    )


# -------------------------------------------------------------------------
# Tool implementations
# -------------------------------------------------------------------------

async def docs_get_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch a Google Doc's content and structure."""
    validated = DocsGetArgs(**args)
    return await docs_get(db, user_id, validated.document_id)


async def docs_create_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Create a new Google Doc."""
    validated = DocsCreateArgs(**args)
    return await docs_create(db, user_id, validated.title, validated.content)


async def docs_update_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Update a Google Doc using one of the supported modes."""
    validated = DocsUpdateArgs(**args)
    return await docs_update(
        db,
        user_id,
        validated.document_id,
        validated.content,
        mode=validated.mode,
        paragraph_number=validated.paragraph_number,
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


DOCS_GET_TOOL_DEF = _make_llm_tool_def(
    name="docs_get",
    description="Retrieve a Google Doc's title, plain text content, numbered paragraph list, tables, and images.",
    args_model=DocsGetArgs,
)

DOCS_CREATE_TOOL_DEF = _make_llm_tool_def(
    name="docs_create",
    description="Create a new Google Doc with an optional initial content.",
    args_model=DocsCreateArgs,
)

DOCS_UPDATE_TOOL_DEF = _make_llm_tool_def(
    name="docs_update",
    description="Update a Google Doc. Modes: append (add to end), replace (clear and replace all), replace_paragraph (replace one paragraph), insert_before_paragraph, insert_after_paragraph. For paragraph modes, provide paragraph_number from docs_get.",
    args_model=DocsUpdateArgs,
)


# -------------------------------------------------------------------------
# Registry mapping
# -------------------------------------------------------------------------

DOCS_TOOLS = {
    "docs_get": {
        "implementation": docs_get_tool,
        "definition": DOCS_GET_TOOL_DEF,
    },
    "docs_create": {
        "implementation": docs_create_tool,
        "definition": DOCS_CREATE_TOOL_DEF,
    },
    "docs_update": {
        "implementation": docs_update_tool,
        "definition": DOCS_UPDATE_TOOL_DEF,
    },
}