# backend/tests/integration/conftest.py
import pytest
from langgraph.runtime import Runtime

from app.agent.context import AgentContext
from app.agent.tools.registry import ALL_TOOLS


@pytest.fixture
def runtime(db_session) -> Runtime[AgentContext]:
    """The runtime LangGraph hands to a node, for calling a node directly."""
    return Runtime(context=AgentContext(db=db_session))


@pytest.fixture
def fake_tool(monkeypatch):
    """Replace what a registered tool does, so nothing ever reaches Google."""

    def replace(name: str, implementation) -> None:
        monkeypatch.setitem(
            ALL_TOOLS, name, {**ALL_TOOLS[name], "implementation": implementation}
        )

    return replace


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    monkeypatch.setattr("app.agent.nodes.tool_executor.NETWORK_RETRY_DELAYS", (0, 0))
