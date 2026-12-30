# backend/app/agent/graph.py
from typing import Literal

from langgraph.graph import END, StateGraph

from app.agent.nodes.load_context import load_context
from app.agent.nodes.agent import agent_node
from app.agent.nodes.policy_check_node import policy_check_node
from app.agent.nodes.confirmation import confirmation_node
from app.agent.nodes.tool_executor import tool_executor_node
from app.agent.nodes.final_response import final_response_node
from app.agent.state import AgentState


# Maximum number of tool calls before the agent is forced to stop
MAX_ITERATIONS = 10


def _should_continue(state: AgentState) -> Literal["final_response", "policy_check"]:
    """
    Decide whether the agent should continue with tool calls or produce a final response.

    If the agent has a final response, go to final_response.
    If the agent has tool calls, go to policy_check for security review.
    If the agent has hit the iteration limit, go to final_response with a message.
    """
    if state.iteration >= MAX_ITERATIONS:
        state.final_response = "I have exceeded the maximum number of steps allowed. Please try breaking your request into smaller parts."
        return "final_response"

    if state.final_response:
        return "final_response"

    if state.tool_calls:
        return "policy_check"

    # Safety fallback
    state.final_response = "I wasn't able to complete your request. Please try rephrasing it."
    return "final_response"


def _policy_router(state: AgentState) -> Literal["tool_executor", "confirmation", "final_response"]:
    """
    Route based on the policy check result.

    If allowed: go to tool_executor.
    If needs confirmation: go to confirmation (wait for user).
    If forbidden: go to final_response with an error message.
    """
    policy_result = state.policy_result

    if policy_result.is_allowed():
        return "tool_executor"

    if policy_result.needs_confirmation():
        return "confirmation"

    # Forbidden or tool not found
    state.final_response = f"I cannot perform that action. {policy_result.reason}"
    return "final_response"


def _confirmation_router(state: AgentState) -> Literal["tool_executor", "final_response"]:
    """
    Route after the user responds to a confirmation request.

    If approved: go to tool_executor.
    If rejected: go to final_response.
    """
    if state.confirmation_status == "approved":
        return "tool_executor"

    # Rejected or still pending (shouldn't happen, but handle gracefully)
    if state.confirmation_status == "rejected":
        state.final_response = "The action was not approved."
    else:
        state.final_response = "Confirmation was not received. Please try again."

    return "final_response"


def _tool_router(state: AgentState) -> Literal["agent", "final_response"]:
    """
    After a tool executes, either go back to the agent or finish.

    If the tool had a fatal error, go to final_response.
    Otherwise, go back to agent for another reasoning step.
    """
    if state.error and not state.retryable:
        state.final_response = state.error
        return "final_response"

    # Go back to the agent to continue the loop
    return "agent"


def build_agent_graph() -> StateGraph:
    """
    Build and return the LangGraph agent graph.

    Nodes:
    - load_context: Initial setup and state population.
    - agent: The LLM reasoning and tool selection node.
    - policy_check: Deterministic security check on tool calls.
    - confirmation: Pause and wait for user approval.
    - tool_executor: Run the tool with retries.
    - final_response: Produce the final message and close the run.

    Edges follow the flow from ARCHITECTURE.md section 9.1.
    """
    graph = StateGraph(AgentState)

    # Add nodes
    graph.add_node("load_context", load_context)
    graph.add_node("agent", agent_node)
    graph.add_node("policy_check", policy_check_node)
    graph.add_node("confirmation", confirmation_node)
    graph.add_node("tool_executor", tool_executor_node)
    graph.add_node("final_response", final_response_node)

    # Entry point
    graph.set_entry_point("load_context")

    # Edge from load_context to agent
    graph.add_edge("load_context", "agent")

    # Conditional edge from agent
    graph.add_conditional_edges(
        "agent",
        _should_continue,
        {
            "policy_check": "policy_check",
            "final_response": "final_response",
        },
    )

    # Conditional edge from policy_check
    graph.add_conditional_edges(
        "policy_check",
        _policy_router,
        {
            "tool_executor": "tool_executor",
            "confirmation": "confirmation",
            "final_response": "final_response",
        },
    )

    # Conditional edge from confirmation
    graph.add_conditional_edges(
        "confirmation",
        _confirmation_router,
        {
            "tool_executor": "tool_executor",
            "final_response": "final_response",
        },
    )

    # Conditional edge from tool_executor
    graph.add_conditional_edges(
        "tool_executor",
        _tool_router,
        {
            "agent": "agent",
            "final_response": "final_response",
        },
    )

    # Edge from final_response to END
    graph.add_edge("final_response", END)

    return graph.compile()