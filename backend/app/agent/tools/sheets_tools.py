# backend/app/agent/tools/sheets_tools.py
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.google.sheets import get as sheets_get, create as sheets_create, update as sheets_update, analyze as sheets_analyze


# -------------------------------------------------------------------------
# Argument schemas
# -------------------------------------------------------------------------

class SheetsGetArgs(BaseModel):
    spreadsheet_id: str = Field(description="The ID of the Google Sheet to retrieve")
    range: Optional[str] = Field(default=None, description="Optional A1 range (e.g. 'Sheet1!A1:C10') to fetch only that portion")


class SheetsCreateArgs(BaseModel):
    title: str = Field(description="Title of the new Google Sheet")
    headers: Optional[List[str]] = Field(default=None, description="Optional header row for the first sheet")
    rows: Optional[List[List[Any]]] = Field(default=None, description="Optional data rows to write to the first sheet")


class SheetsUpdateArgs(BaseModel):
    spreadsheet_id: str = Field(description="The ID of the Google Sheet to update")
    values: List[List[Any]] = Field(description="The values to write (rows of cells)")
    range: Optional[str] = Field(default=None, description="A1 range for 'range', 'cell', or 'formula' modes. Not used for 'append'.")
    mode: Literal["range", "cell", "append", "formula"] = Field(
        default="range",
        description="Update mode: range (replace a range), cell (single cell), append (add rows to the end), formula (write formulas)"
    )
    sheet_name: Optional[str] = Field(default=None, description="Sheet name for 'append' mode (defaults to 'Sheet1')")


class SheetsAnalyzeArgs(BaseModel):
    spreadsheet_id: str = Field(description="The ID of the Google Sheet to analyze")
    range: str = Field(description="A1 range to analyze (e.g. 'Sheet1!A1:C10')")


# -------------------------------------------------------------------------
# Tool implementations
# -------------------------------------------------------------------------

async def sheets_get_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch data from a Google Sheet."""
    validated = SheetsGetArgs(**args)
    return await sheets_get(db, user_id, validated.spreadsheet_id, validated.range)


async def sheets_create_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Create a new Google Sheet."""
    validated = SheetsCreateArgs(**args)
    return await sheets_create(db, user_id, validated.title, validated.headers, validated.rows)


async def sheets_update_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Update a Google Sheet."""
    validated = SheetsUpdateArgs(**args)
    return await sheets_update(
        db,
        user_id,
        validated.spreadsheet_id,
        validated.values,
        range=validated.range,
        mode=validated.mode,
        sheet_name=validated.sheet_name,
    )


async def sheets_analyze_tool(
    db: AsyncSession,
    user_id: UUID,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    """Analyze a range of cells in a Google Sheet for column statistics."""
    validated = SheetsAnalyzeArgs(**args)
    return await sheets_analyze(db, user_id, validated.spreadsheet_id, validated.range)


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


SHEETS_GET_TOOL_DEF = _make_llm_tool_def(
    name="sheets_get",
    description="Read data from a Google Sheet. Can fetch a specific range or the entire sheet.",
    args_model=SheetsGetArgs,
)

SHEETS_CREATE_TOOL_DEF = _make_llm_tool_def(
    name="sheets_create",
    description="Create a new Google Sheet with optional headers and initial data rows.",
    args_model=SheetsCreateArgs,
)

SHEETS_UPDATE_TOOL_DEF = _make_llm_tool_def(
    name="sheets_update",
    description="Update a Google Sheet. Modes: range (replace a range), cell (single cell), append (add rows), formula (write formulas). Prefer formulas for calculations.",
    args_model=SheetsUpdateArgs,
)

SHEETS_ANALYZE_TOOL_DEF = _make_llm_tool_def(
    name="sheets_analyze",
    description="Analyze a range of cells in a Google Sheet. Returns column statistics: null counts, data types, numeric summaries (min, max, average, sum).",
    args_model=SheetsAnalyzeArgs,
)


# -------------------------------------------------------------------------
# Registry mapping
# -------------------------------------------------------------------------

SHEETS_TOOLS = {
    "sheets_get": {
        "implementation": sheets_get_tool,
        "definition": SHEETS_GET_TOOL_DEF,
    },
    "sheets_create": {
        "implementation": sheets_create_tool,
        "definition": SHEETS_CREATE_TOOL_DEF,
    },
    "sheets_update": {
        "implementation": sheets_update_tool,
        "definition": SHEETS_UPDATE_TOOL_DEF,
    },
    "sheets_analyze": {
        "implementation": sheets_analyze_tool,
        "definition": SHEETS_ANALYZE_TOOL_DEF,
    },
}