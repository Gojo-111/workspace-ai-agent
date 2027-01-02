# backend/tests/api/test_agent_runs.py
import json
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from app.middleware.csrf import CSRF_HEADER_NAME
from app.models.conversation import Conversation
from fakes import answer, call


URL = "/api/v1/agent/runs"


def read_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.split("\n\n"):
        if block.startswith("event: "):
            event_line, data_line = block.split("\n")
            events.append(
                (
                    event_line.removeprefix("event: "),
                    json.loads(data_line.removeprefix("data: ")),
                )
            )
    return events


@pytest.fixture
async def user(user_factory, sign_in):
    user = await user_factory()
    await sign_in(user)
    return user


async def test_run_is_streamed_from_start_to_end(client, user, llm, fake_tool):
    fake_tool("drive_search", AsyncMock(return_value=[{"id": "f1"}]))
    llm.side_effect = [call("drive_search", query="resume"), answer("Found it.")]

    response = await client.post(URL, json={"message": "Find my resume"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response.text)
    assert [name for name, _ in events] == [
        "run.started",
        "tool.started",
        "tool.completed",
        "message.delta",
        "message.delta",
        "run.completed",
    ]
    assert events[-1][1]["message"] == "Found it."


async def test_second_message_continues_the_conversation(client, user, llm):
    llm.side_effect = [answer("Hello Dany."), answer("You said hi.")]

    first = await client.post(URL, json={"message": "Hi"})
    conversation_id = read_events(first.text)[0][1]["conversation_id"]
    await client.post(
        URL,
        json={"message": "What did I say?", "conversation_id": conversation_id},
    )

    sent = llm.call_args.kwargs["messages"][2:]
    assert [m["content"] for m in sent] == ["Hi", "Hello Dany.", "What did I say?"]


async def test_agent_is_told_what_is_open(client, user, llm):
    llm.side_effect = [answer("A summary.")]

    await client.post(
        URL,
        json={
            "message": "Summarize this",
            "context": {"application": "docs", "document_id": "d1"},
        },
    )

    assert '"document_id": "d1"' in llm.call_args.kwargs["messages"][2]["content"]


async def test_must_be_signed_in(client, llm):
    response = await client.post(URL, json={"message": "Hi"})

    assert response.status_code == 401
    llm.assert_not_called()


async def test_csrf_token_is_required(client, user, llm):
    del client.headers[CSRF_HEADER_NAME]

    response = await client.post(URL, json={"message": "Hi"})

    assert response.status_code == 403
    llm.assert_not_called()


async def test_someone_elses_conversation_looks_like_it_does_not_exist(
    client, db_session, user, user_factory, llm
):
    other = await user_factory(email="other@example.com")
    conversation = Conversation(user_id=other.id, title="Private")
    db_session.add(conversation)
    await db_session.commit()

    responses = [
        await client.post(URL, json={"message": "Hi", "conversation_id": str(id)})
        for id in (conversation.id, uuid4())
    ]

    assert [r.status_code for r in responses] == [404, 404]
    assert responses[0].json() == responses[1].json()
    llm.assert_not_called()


async def test_client_cannot_choose_the_user(
    client, db_session, user, user_factory, llm
):
    """A user_id in the body is ignored, the session decides."""
    other = await user_factory(email="other@example.com")
    llm.side_effect = [answer("Hi")]

    response = await client.post(
        URL, json={"message": "Hi", "user_id": str(other.id)}
    )
    conversation_id = read_events(response.text)[0][1]["conversation_id"]

    conversation = await db_session.get(Conversation, UUID(conversation_id))
    assert conversation.user_id == user.id


@pytest.mark.parametrize("message", ["", "   ", "x" * 10_001])
async def test_empty_or_huge_messages_are_refused(client, user, llm, message):
    response = await client.post(URL, json={"message": message})

    assert response.status_code == 422
    llm.assert_not_called()


async def start_run(client, message: str = "Hi") -> str:
    response = await client.post(URL, json={"message": message})
    return read_events(response.text)[0][1]["run_id"]


async def test_finished_run_can_be_read_later(client, user, llm, fake_tool):
    fake_tool("docs_get", AsyncMock(return_value={"content": "SECRET"}))
    llm.side_effect = [call("docs_get", document_id="d1"), answer("A summary.")]
    run_id = await start_run(client)

    run = (await client.get(f"{URL}/{run_id}")).json()

    assert run["status"] == "completed"
    assert run["message"] == "A summary."
    assert run["pending_action"] is None
    [step] = run["steps"]
    assert (step["tool"], step["status"]) == ("docs_get", "completed")
    assert "SECRET" not in str(run)


async def test_paused_run_shows_the_action_to_approve(client, user, llm):
    email = {"to": "boss@example.com", "subject": "Report", "body": "It is late."}
    llm.side_effect = [call("gmail_send_message", **email)]
    run_id = await start_run(client)

    run = (await client.get(f"{URL}/{run_id}")).json()

    assert run["status"] == "awaiting_approval"
    assert run["pending_action"]["arguments"] == email
    assert run["message"] is None


async def test_someone_elses_run_looks_like_it_does_not_exist(
    client, user, user_factory, sign_in, llm
):
    llm.side_effect = [answer("Private")]
    run_id = await start_run(client)
    await sign_in(await user_factory(email="other@example.com"))

    responses = [await client.get(f"{URL}/{id}") for id in (run_id, uuid4())]

    assert [r.status_code for r in responses] == [404, 404]
    assert responses[0].json() == responses[1].json()


async def test_eleventh_run_in_a_minute_is_refused(client, user, llm):
    llm.side_effect = lambda **_: answer("Hi")

    statuses = [
        (await client.post(URL, json={"message": "Hi"})).status_code for _ in range(11)
    ]

    assert statuses == [200] * 10 + [429]
    assert llm.call_count == 10
