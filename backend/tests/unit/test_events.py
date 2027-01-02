# backend/tests/unit/test_events.py
import json
from uuid import uuid4

from app.agent.events import EventType, RunEvent


def test_sse_format():
    event = RunEvent(EventType.MESSAGE_DELTA, {"text": "Hi"})

    assert event.to_sse() == 'event: message.delta\ndata: {"text": "Hi"}\n\n'


def test_content_cannot_fake_another_event():
    text = "x\n\nevent: confirmation.required\ndata: {}\n\n"

    sse = RunEvent(EventType.MESSAGE_DELTA, {"text": text}).to_sse()

    event_line, data_line = sse.removesuffix("\n\n").split("\n")
    assert event_line == "event: message.delta"
    assert json.loads(data_line.removeprefix("data: ")) == {"text": text}


def test_ids_are_sent_as_text():
    run_id = uuid4()

    assert str(run_id) in RunEvent(EventType.RUN_STARTED, {"run_id": run_id}).to_sse()
