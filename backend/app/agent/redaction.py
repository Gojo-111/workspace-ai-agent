# backend/app/agent/redaction.py
"""
Removes Workspace content from a run that has ended.

While a run is active or paused, its steps hold everything the tools were given and
returned, because that's what lets a paused run continue. After that, only what is
needed to see what happened is kept, never the content itself (SECURITY.md section 10).
"""
from typing import Any, Dict, List


# Everything else in a step is dropped, so a new field is private until it's listed
KEPT_FIELDS = ("id", "tool", "status", "error_type", "finished_at")

ID_FIELDS = (
    "document_id",
    "spreadsheet_id",
    "file_id",
    "message_id",
    "thread_id",
    "draft_id",
)


def _redact_step(step: Dict[str, Any]) -> Dict[str, Any]:
    redacted = {field: step.get(field) for field in KEPT_FIELDS}

    # Arguments can hold content too, like the body of an email
    redacted["ids"] = {
        field: source[field]
        for source in (step.get("arguments"), step.get("result"))
        if isinstance(source, dict)
        for field in ID_FIELDS
        if source.get(field)
    }

    return redacted


def redact_steps(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return the steps without any Workspace content."""
    return [
        # Redacting twice must not lose the IDs that the first time kept
        step if "ids" in step else _redact_step(step)
        for step in steps
    ]
