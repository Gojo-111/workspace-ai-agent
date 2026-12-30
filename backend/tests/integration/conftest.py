# backend/tests/integration/conftest.py
import pytest
from langgraph.runtime import Runtime

from app.agent.context import AgentContext


@pytest.fixture
def runtime(db_session) -> Runtime[AgentContext]:
    """The runtime LangGraph hands to a node, for calling a node directly."""
    return Runtime(context=AgentContext(db=db_session))
