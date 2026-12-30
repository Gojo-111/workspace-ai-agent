# backend/tests/unit/test_policy_check.py
"""
Unit tests for policy_check.py.

This is the most important test file in the project (SECURITY.md §12).
Every tool's expected outcome must have its own assertion.
"""

import pytest

from app.agent.policy_check import (
    PolicyDecision,
    PolicyResult,
    check_policy,
    get_policy_decision,
    is_tool_allowed,
    is_tool_forbidden,
    POLICY_RULES,
    FORBIDDEN_TOOLS,
)
from app.agent.tools.registry import get_all_tool_names


# -------------------------------------------------------------------------
# PolicyResult tests
# -------------------------------------------------------------------------

def test_policy_result_is_allowed():
    result = PolicyResult(PolicyDecision.ALLOWED)
    assert result.is_allowed() is True
    assert result.needs_confirmation() is False
    assert result.is_forbidden() is False


def test_policy_result_needs_confirmation():
    result = PolicyResult(PolicyDecision.NEEDS_CONFIRMATION)
    assert result.is_allowed() is False
    assert result.needs_confirmation() is True
    assert result.is_forbidden() is False


def test_policy_result_forbidden():
    result = PolicyResult(PolicyDecision.FORBIDDEN)
    assert result.is_allowed() is False
    assert result.needs_confirmation() is False
    assert result.is_forbidden() is True


def test_policy_result_tool_not_found():
    result = PolicyResult(PolicyDecision.TOOL_NOT_FOUND)
    assert result.is_allowed() is False
    assert result.needs_confirmation() is False
    assert result.is_forbidden() is True


# -------------------------------------------------------------------------
# Drive tools - ALLOWED
# -------------------------------------------------------------------------

def test_policy_check_drive_search_allowed():
    result = check_policy("drive_search")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_drive_get_file_allowed():
    result = check_policy("drive_get_file")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


# -------------------------------------------------------------------------
# Docs tools - ALLOWED
# -------------------------------------------------------------------------

def test_policy_check_docs_get_allowed():
    result = check_policy("docs_get")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_docs_create_allowed():
    result = check_policy("docs_create")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_docs_update_allowed():
    result = check_policy("docs_update")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


# -------------------------------------------------------------------------
# Sheets tools - ALLOWED
# -------------------------------------------------------------------------

def test_policy_check_sheets_get_allowed():
    result = check_policy("sheets_get")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_sheets_create_allowed():
    result = check_policy("sheets_create")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_sheets_update_allowed():
    result = check_policy("sheets_update")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_sheets_analyze_allowed():
    result = check_policy("sheets_analyze")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


# -------------------------------------------------------------------------
# Gmail tools - ALLOWED (read and draft)
# -------------------------------------------------------------------------

def test_policy_check_gmail_search_allowed():
    result = check_policy("gmail_search")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_gmail_get_allowed():
    result = check_policy("gmail_get")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


def test_policy_check_gmail_create_draft_allowed():
    result = check_policy("gmail_create_draft")
    assert result.decision == PolicyDecision.ALLOWED
    assert result.is_allowed() is True


# -------------------------------------------------------------------------
# Gmail tools - NEEDS_CONFIRMATION (send tools)
# -------------------------------------------------------------------------

def test_policy_check_gmail_send_draft_needs_confirmation():
    result = check_policy("gmail_send_draft")
    assert result.decision == PolicyDecision.NEEDS_CONFIRMATION
    assert result.needs_confirmation() is True
    assert result.is_allowed() is False


def test_policy_check_gmail_send_message_needs_confirmation():
    result = check_policy("gmail_send_message")
    assert result.decision == PolicyDecision.NEEDS_CONFIRMATION
    assert result.needs_confirmation() is True
    assert result.is_allowed() is False


# -------------------------------------------------------------------------
# Forbidden tools - FORBIDDEN (explicitly listed as non-existent)
# -------------------------------------------------------------------------

def test_policy_check_drive_delete_forbidden():
    result = check_policy("drive_delete")
    assert result.decision == PolicyDecision.FORBIDDEN
    assert result.is_forbidden() is True


def test_policy_check_drive_move_forbidden():
    result = check_policy("drive_move")
    assert result.decision == PolicyDecision.FORBIDDEN
    assert result.is_forbidden() is True


def test_policy_check_docs_delete_forbidden():
    result = check_policy("docs_delete")
    assert result.decision == PolicyDecision.FORBIDDEN
    assert result.is_forbidden() is True


def test_policy_check_gmail_auto_reply_forbidden():
    result = check_policy("gmail_auto_reply")
    assert result.decision == PolicyDecision.FORBIDDEN
    assert result.is_forbidden() is True


def test_policy_check_gmail_delete_forbidden():
    result = check_policy("gmail_delete")
    assert result.decision == PolicyDecision.FORBIDDEN
    assert result.is_forbidden() is True


# -------------------------------------------------------------------------
# Unknown tools - TOOL_NOT_FOUND
# -------------------------------------------------------------------------

def test_policy_check_unknown_tool_not_found():
    result = check_policy("some_unknown_tool")
    assert result.decision == PolicyDecision.TOOL_NOT_FOUND
    assert result.is_forbidden() is True
    assert "not registered" in result.reason.lower()


# -------------------------------------------------------------------------
# Helper function tests
# -------------------------------------------------------------------------

def test_get_policy_decision_returns_correct_value():
    assert get_policy_decision("drive_search") == PolicyDecision.ALLOWED
    assert get_policy_decision("gmail_send_message") == PolicyDecision.NEEDS_CONFIRMATION
    assert get_policy_decision("drive_delete") == PolicyDecision.FORBIDDEN
    assert get_policy_decision("unknown") == PolicyDecision.TOOL_NOT_FOUND


def test_is_tool_allowed_returns_correct_boolean():
    assert is_tool_allowed("drive_search") is True
    assert is_tool_allowed("gmail_send_message") is False
    assert is_tool_allowed("drive_delete") is False
    assert is_tool_allowed("unknown") is False


def test_is_tool_forbidden_returns_correct_boolean():
    assert is_tool_forbidden("drive_search") is False
    assert is_tool_forbidden("gmail_send_message") is False  # Needs confirmation, not forbidden
    assert is_tool_forbidden("drive_delete") is True
    assert is_tool_forbidden("unknown") is True


# -------------------------------------------------------------------------
# Registry consistency tests
# -------------------------------------------------------------------------

def test_all_registered_tools_have_policy_rules():
    """Every registered tool must have a policy rule."""
    registered_tools = get_all_tool_names()
    missing_rules = []

    for tool_name in registered_tools:
        if tool_name not in POLICY_RULES:
            missing_rules.append(tool_name)

    assert not missing_rules, f"Tools missing from POLICY_RULES: {missing_rules}"


def test_all_policy_rules_correspond_to_tools():
    """Every policy rule should correspond to a registered tool or explicitly forbidden tool."""
    # Collect all valid tool names (registered + forbidden)
    valid_tools = set(get_all_tool_names()) | FORBIDDEN_TOOLS

    # Also allow TOOL_NOT_FOUND results (tools that simply don't exist)
    # So we only check tools that have policy rules but aren't in the registry

    for tool_name in POLICY_RULES:
        # If it's in FORBIDDEN_TOOLS, it's explicitly allowed to be absent from registry
        if tool_name in FORBIDDEN_TOOLS:
            continue
        # Otherwise, it should be in the registry
        assert tool_name in get_all_tool_names(), f"Policy rule for '{tool_name}' but tool not registered"


def test_all_tools_have_correct_policy_decision():
    """Verify every registered tool has the expected policy decision."""
    for tool_name in get_all_tool_names():
        policy = get_policy_decision(tool_name)
        assert policy is not None, f"Tool '{tool_name}' has no policy rule"

        # Check policy is either ALLOWED or NEEDS_CONFIRMATION (never FORBIDDEN for registered tools)
        assert policy in (PolicyDecision.ALLOWED, PolicyDecision.NEEDS_CONFIRMATION), \
            f"Tool '{tool_name}' has policy {policy}, expected ALLOWED or NEEDS_CONFIRMATION"

    # Verify send tools specifically
    send_tools = ["gmail_send_draft", "gmail_send_message"]
    for tool in send_tools:
        assert get_policy_decision(tool) == PolicyDecision.NEEDS_CONFIRMATION


def test_forbidden_tools_not_in_registry():
    """Forbidden tools should not be in the registry."""
    registry_tools = set(get_all_tool_names())
    for tool in FORBIDDEN_TOOLS:
        assert tool not in registry_tools, f"'{tool}' is in FORBIDDEN_TOOLS but also in registry"


def test_policy_check_with_args_ignores_args():
    """Tool arguments don't affect policy decisions in the current implementation."""
    # The current implementation ignores args, so passing args should return the same result
    result_no_args = check_policy("drive_search")
    result_with_args = check_policy("drive_search", {"query": "test"})

    assert result_no_args.decision == result_with_args.decision
    assert result_no_args.is_allowed() == result_with_args.is_allowed()