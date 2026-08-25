# backend/app/agent/tools/drive_tools.py
from typing import Any, Dict, List
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.google.drive import search as drive_search, get_file as drive_get_file


# -------------------------------------------------------------------------
# Argument schemas (Pydantic models for validation and LLM tool definitions)
# -------------------------------------------------------------------------

class DriveSearchArgs(BaseModel):
    query: str = Field(description="Search query to match against file names")
    page_size: int = Field(default=10, description="Maximum number of results to return", ge=1, le=100)


class DriveGetFileArgs(BaseModel):
    file_id: str = Field(description="The ID of the Drive file to retrieve metadata for")


# -------------------------------------------------------------------------
# Tool implementations (callable functions)
# -------------------------------------------------------------------------

async def drive_search_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Search Drive for files matching a name query."""
    validated = DriveSearchArgs(**args)
    return await drive_search(db, user_id, validated.query, validated.page_size)


async def drive_get_file_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Get metadata for a single Drive file by ID."""
    validated = DriveGetFileArgs(**args)
    return await drive_get_file(db, user_id, validated.file_id)


# -------------------------------------------------------------------------
# Tool definitions for the LLM (function calling schema)
# -------------------------------------------------------------------------

def _make_llm_tool_def(name: str, description: str, args_model: BaseModel) -> Dict[str, Any]:
    """Build a tool definition for the LLM from a Pydantic model."""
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


DRIVE_SEARCH_TOOL_DEF = _make_llm_tool_def(
    name="drive_search",
    description="Search Google Drive for files by name. Returns a list of files with id, name, mimeType, webViewLink, and modifiedTime.",
    args_model=DriveSearchArgs,
)

DRIVE_GET_FILE_TOOL_DEF = _make_llm_tool_def(
    name="drive_get_file",
    description="Get metadata for a specific file in Google Drive. Returns id, name, mimeType, webViewLink, and modifiedTime.",
    args_model=DriveGetFileArgs,
)


# Mapping from tool name to implementation and definition for lookup
DRIVE_TOOLS = {
    "drive_search": {
        "implementation": drive_search_tool,
        "definition": DRIVE_SEARCH_TOOL_DEF,
    },
    "drive_get_file": {
        "implementation": drive_get_file_tool,
        "definition": DRIVE_GET_FILE_TOOL_DEF,
    },
}