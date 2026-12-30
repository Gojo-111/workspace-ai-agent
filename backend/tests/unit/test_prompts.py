# backend/tests/unit/test_prompts.py
import re

import pytest

from app.agent.tools.registry import get_all_tool_names
from app.ai.prompts.developer_prompt import DEVELOPER_PROMPT
from app.ai.prompts.system_prompt import SYSTEM_PROMPT


TOOL_MENTION = re.compile(r"\b(?:drive|docs|sheets|gmail)[._][a-z_]+")


@pytest.mark.parametrize("prompt", [SYSTEM_PROMPT, DEVELOPER_PROMPT])
def test_prompts_only_mention_tools_that_exist(prompt):
    """A wrong name makes the LLM call a tool that policy_check then refuses."""
    mentioned = set(TOOL_MENTION.findall(prompt))

    assert mentioned
    assert mentioned <= set(get_all_tool_names())
