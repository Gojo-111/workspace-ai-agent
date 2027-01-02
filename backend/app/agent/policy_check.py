# backend/app/agent/policy_check.py
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional


class PolicyDecision(str, Enum):
    ALLOWED = "allowed"
    NEEDS_CONFIRMATION = "needs_confirmation"
    FORBIDDEN = "forbidden"
    TOOL_NOT_FOUND = "tool_not_found"


@dataclass(frozen=True)
class PolicyResult:
    """Result of a policy check."""
    decision: PolicyDecision
    reason: str = ""

    def is_allowed(self) -> bool:
        return self.decision == PolicyDecision.ALLOWED

    def needs_confirmation(self) -> bool:
        return self.decision == PolicyDecision.NEEDS_CONFIRMATION

    def is_forbidden(self) -> bool:
        return self.decision in (PolicyDecision.FORBIDDEN, PolicyDecision.TOOL_NOT_FOUND)


# -------------------------------------------------------------------------
# Rule table: tool name -> policy decision
# 
# Based on SECURITY.md §8:
# - drive.search, drive.get_file: allowed
# - docs.*: allowed
# - sheets.*: allowed
# - gmail.search, gmail.get, gmail.create_draft: allowed
# - gmail.send (gmail_send_message): needs_confirmation
# - Any tool not in this table: forbidden (doesn't exist)
# -------------------------------------------------------------------------

POLICY_RULES: Dict[str, PolicyDecision] = {
    # Drive tools
    "drive_search": PolicyDecision.ALLOWED,
    "drive_get_file": PolicyDecision.ALLOWED,

    # Docs tools
    "docs_get": PolicyDecision.ALLOWED,
    "docs_create": PolicyDecision.ALLOWED,
    "docs_update": PolicyDecision.ALLOWED,

    # Sheets tools
    "sheets_get": PolicyDecision.ALLOWED,
    "sheets_create": PolicyDecision.ALLOWED,
    "sheets_update": PolicyDecision.ALLOWED,
    "sheets_analyze": PolicyDecision.ALLOWED,

    # Gmail tools - read and draft are allowed
    "gmail_search": PolicyDecision.ALLOWED,
    "gmail_get": PolicyDecision.ALLOWED,
    "gmail_create_draft": PolicyDecision.ALLOWED,

    # Gmail tools that send emails - require confirmation
    "gmail_send_message": PolicyDecision.NEEDS_CONFIRMATION,
}

# Tools that are explicitly forbidden (they don't exist in the MVP)
FORBIDDEN_TOOLS = {
    "drive_delete",
    "drive_move",
    "docs_delete",
    "gmail_auto_reply",
    "gmail_delete",
    "gmail_send_draft",  # approving it would only show a draft ID, not the email
}


def check_policy(tool_name: str, tool_args: Optional[Dict[str, Any]] = None) -> PolicyResult:
    """
    Check if a tool call is allowed, needs confirmation, or is forbidden.

    Args:
        tool_name: The name of the tool being called.
        tool_args: The arguments of the tool call (reserved for future use).

    Returns:
        A PolicyResult with the decision and a reason message.
    """
    if tool_name in FORBIDDEN_TOOLS:
        return PolicyResult(
            PolicyDecision.FORBIDDEN,
            f"Tool '{tool_name}' is not implemented in the MVP."
        )

    decision = POLICY_RULES.get(tool_name)

    if decision is None:
        return PolicyResult(
            PolicyDecision.TOOL_NOT_FOUND,
            f"Tool '{tool_name}' is not registered."
        )

    return PolicyResult(decision, f"Tool '{tool_name}' is {decision.value}.")


def get_policy_decision(tool_name: str) -> Optional[PolicyDecision]:
    """Get the policy decision for a tool without checking arguments."""
    result = check_policy(tool_name)
    return result.decision


def is_tool_allowed(tool_name: str) -> bool:
    """Check if a tool is allowed without requiring confirmation."""
    return check_policy(tool_name).is_allowed()


def is_tool_forbidden(tool_name: str) -> bool:
    """Check if a tool is forbidden."""
    return check_policy(tool_name).is_forbidden()