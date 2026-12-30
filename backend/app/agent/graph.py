# backend/app/agent/graph.py
from typing import Literal

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agent.context import AgentContext
from app.agent.limits import MAX_ITERATIONS
from app.agent.nodes.load_context import load_context
from app.agent.nodes.agent import agent_node
from app.agent.nodes.policy_check_node import policy_check_node
from app.agent.nodes.confirmation import confirmation_node
from app.agent.nodes.tool_executor import tool_executor_node
from app.agent.nodes.final_response import final_response_node
from app.agent.state import AgentState


# LangGraph's own safety net. Each tool call takes three nodes, so this stays above
# what MAX_ITERATIONS allows and our own limit is always the one that is reached.
RECURSION_LIMIT = MAX_ITERATIONS * 3 + 10


# The routers below only read the state. LangGraph ignores any change made to it
# inside a router, so messages for the user have to be set by the nodes.


def _agent_router(state: AgentState) -> Literal["policy_check", "final_response"]:
    """Every tool call goes through policy_check, there is no other way to a tool."""
    return "policy_check" if state.tool_calls else "final_response"


def _policy_router(
    state: AgentState,
) -> Literal["tool_executor", "confirmation", "final_response"]:
    """Anything that isn't explicitly allowed or confirmable ends the run."""
    if state.policy_result.is_allowed():
        return "tool_executor"

    if state.policy_result.needs_confirmation():
        return "confirmation"

    return "final_response"


def _tool_router(state: AgentState) -> Literal["agent", "final_response"]:
    """Go back to the agent, unless the tool failed for good."""
    return "final_response" if state.final_response else "agent"


def build_agent_graph() -> CompiledStateGraph:
    """
    Build and return the LangGraph agent graph.

    Nodes:
    - load_context: Initial setup and state population.
    - agent: The LLM reasoning and tool selection node.
    - policy_check: Deterministic security check on tool calls.
    - confirmation: Save the action that needs approval and stop.
    - tool_executor: Run the tool with retries.
    - final_response: Produce the final message and close the run.

    Edges follow the flow from ARCHITECTURE.md section 9.1.
    """
    graph = StateGraph(AgentState, context_schema=AgentContext)

    graph.add_node("load_context", load_context)
    graph.add_node("agent", agent_node)
    graph.add_node("policy_check", policy_check_node)
    graph.add_node("confirmation", confirmation_node)
    graph.add_node("tool_executor", tool_executor_node)
    graph.add_node("final_response", final_response_node)

    graph.set_entry_point("load_context")
    graph.add_edge("load_context", "agent")

    graph.add_conditional_edges("agent", _agent_router)
    graph.add_conditional_edges("policy_check", _policy_router)
    graph.add_conditional_edges("tool_executor", _tool_router)

    # The run is paused in the database, so the graph itself is done for now
    graph.add_edge("confirmation", END)
    graph.add_edge("final_response", END)

    return graph.compile().with_config(recursion_limit=RECURSION_LIMIT)
