# backend/app/agent/tools/registry.py
from typing import Any, Dict, List, Optional

from app.agent.tools.drive_tools import DRIVE_TOOLS
from app.agent.tools.docs_tools import DOCS_TOOLS
from app.agent.tools.sheets_tools import SHEETS_TOOLS
from app.agent.tools.gmail_tools import GMAIL_TOOLS


# -------------------------------------------------------------------------
# Tool registry: maps tool names to their implementation and definition
# -------------------------------------------------------------------------

# Merge all tool registries into a single lookup
ALL_TOOLS: Dict[str, Dict[str, Any]] = {}
ALL_TOOLS.update(DRIVE_TOOLS)
ALL_TOOLS.update(DOCS_TOOLS)
ALL_TOOLS.update(SHEETS_TOOLS)
ALL_TOOLS.update(GMAIL_TOOLS)


def get_tool_definition(tool_name: str) -> Optional[Dict[str, Any]]:
    """Get the LLM tool definition (function calling schema) for a given tool name."""
    tool = ALL_TOOLS.get(tool_name)
    if tool:
        return tool["definition"]
    return None


def get_tool_implementation(tool_name: str):
    """Get the implementation function for a given tool name."""
    tool = ALL_TOOLS.get(tool_name)
    if tool:
        return tool["implementation"]
    return None


def get_all_tool_definitions() -> List[Dict[str, Any]]:
    """Get all tool definitions as a list for the LLM."""
    return [tool["definition"] for tool in ALL_TOOLS.values()]


def get_all_tool_names() -> List[str]:
    """Get all registered tool names."""
    return list(ALL_TOOLS.keys())


def tool_exists(tool_name: str) -> bool:
    """Check if a tool is registered."""
    return tool_name in ALL_TOOLS