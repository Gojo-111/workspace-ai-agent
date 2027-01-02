# backend/tests/unit/test_agent_node.py
from unittest.mock import patch
from uuid import uuid4

from langgraph.runtime import Runtime

from app.agent.limits import MAX_ITERATIONS
from app.agent.nodes.agent import LLM_ERROR_MESSAGE, STEP_LIMIT_MESSAGE, agent_node
from app.agent.events import EventType, RunEvent
from app.agent.state import AgentState, Message, ToolCall
from fakes import FakeLLM


def make_state(**kwargs) -> AgentState:
    kwargs.setdefault("messages", [Message(role="user", content="Find my resume")])
    return AgentState(user_id=uuid4(), **kwargs)


def llm_tool_call(name: str = "drive_search", id: str = "call_a", **arguments) -> dict:
    return {
        "id": id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


async def run_agent(state: AgentState, response) -> tuple[dict, list]:
    """Run the node against a fake LLM. Returns its update and what the LLM was sent."""
    update, llm, _ = await stream_agent(state, response)
    return update, llm.respond.call_args.kwargs["messages"]


async def stream_agent(
    state: AgentState, response
) -> tuple[dict, FakeLLM, list[RunEvent]]:
    llm = FakeLLM()
    llm.respond.side_effect = [response]
    events: list[RunEvent] = []

    with patch("app.agent.nodes.agent.get_provider", return_value=llm):
        update = await agent_node(state, Runtime(stream_writer=events.append))

    return update, llm, events


async def test_plain_answer_is_the_final_response():
    update, _ = await run_agent(make_state(), {"content": "Hello!"})

    assert update["final_response"] == "Hello!"
    assert update["tool_calls"] == []


async def test_tool_call_wins_over_accompanying_text():
    update, _ = await run_agent(
        make_state(),
        {"content": "Let me look.", "tool_calls": [llm_tool_call(query="resume")]},
    )

    assert "final_response" not in update
    assert update["tool_calls"][0].name == "drive_search"
    assert update["iteration"] == 1
    assert update["messages"][-1].content == "Let me look."


async def test_only_the_first_tool_call_is_kept():
    """A second call must not slip through next to one that policy_check allowed."""
    update, _ = await run_agent(
        make_state(),
        {
            "content": None,
            "tool_calls": [
                llm_tool_call("drive_search", id="call_a", query="resume"),
                llm_tool_call("gmail_send_message", id="call_b", to="x@example.com"),
            ],
        },
    )

    assert [call.id for call in update["tool_calls"]] == ["call_a"]
    assert [call.id for call in update["messages"][-1].tool_calls] == ["call_a"]


async def test_llm_sees_previous_tool_calls_and_results():
    call = ToolCall(id="call_a", name="drive_search", arguments={"query": "resume"})
    state = make_state(
        messages=[
            Message(role="user", content="Find my resume"),
            Message(role="assistant", content="", tool_calls=[call]),
            Message(role="tool", content='[{"id": "f1"}]', tool_call_id="call_a"),
        ]
    )

    _, sent = await run_agent(state, {"content": "Found it."})

    assert sent[-2]["tool_calls"][0]["function"]["name"] == "drive_search"
    assert sent[-1] == {
        "role": "tool",
        "content": '[{"id": "f1"}]',
        "tool_call_id": "call_a",
    }


async def test_llm_failure_is_not_shown_to_the_user():
    update, _ = await run_agent(make_state(), RuntimeError("secret internal detail"))

    assert update["final_response"] == LLM_ERROR_MESSAGE
    assert update["error"] == "secret internal detail"


async def test_llm_is_told_what_the_user_has_open():
    state = make_state(current_context={"application": "docs", "document_id": "abc"})

    _, sent = await run_agent(state, {"content": "Here is a summary."})

    assert sent[2]["role"] == "user"
    assert '"document_id": "abc"' in sent[2]["content"]


async def test_no_context_message_when_nothing_is_open():
    _, sent = await run_agent(make_state(), {"content": "Hello!"})

    assert [m["role"] for m in sent] == ["system", "developer", "user"]


async def test_tool_call_past_the_step_limit_is_refused():
    update, _ = await run_agent(
        make_state(iteration=MAX_ITERATIONS),
        {"content": None, "tool_calls": [llm_tool_call(query="resume")]},
    )

    assert update["final_response"] == STEP_LIMIT_MESSAGE
    assert update["tool_calls"] == []


async def test_agent_can_still_answer_after_its_last_step():
    update, _ = await run_agent(
        make_state(iteration=MAX_ITERATIONS), {"content": "All done."}
    )

    assert update["final_response"] == "All done."


async def test_answer_is_streamed_as_it_arrives():
    update, _, events = await stream_agent(make_state(), {"content": "Here you go"})

    assert {event.type for event in events} == {EventType.MESSAGE_DELTA}
    assert [event.data["text"] for event in events] == ["Here ", "you ", "go"]
    assert update["final_response"] == "Here you go"
