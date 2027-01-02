# backend/tests/unit/test_redaction.py
import json

from app.agent.redaction import redact_steps


def make_step(**kwargs) -> dict:
    return {
        "id": "call_a",
        "tool": "docs_get",
        "arguments": {},
        "status": "completed",
        "result": None,
        "error": None,
        "error_type": None,
        "finished_at": "2027-01-01T00:00:00+00:00",
        **kwargs,
    }


def test_document_content_is_removed_but_its_id_is_kept():
    [step] = redact_steps(
        [
            make_step(
                arguments={"document_id": "d1"},
                result={"document_id": "d1", "title": "SECRET", "content": "SECRET"},
            )
        ]
    )

    assert step == {
        "id": "call_a",
        "tool": "docs_get",
        "status": "completed",
        "error_type": None,
        "finished_at": "2027-01-01T00:00:00+00:00",
        "ids": {"document_id": "d1"},
    }


def test_content_in_arguments_is_removed():
    steps = redact_steps(
        [
            make_step(
                tool="gmail_send_message",
                arguments={"to": "SECRET", "subject": "SECRET", "body": "SECRET"},
                result={"message_id": "m1", "thread_id": "t1"},
            )
        ]
    )

    assert "SECRET" not in json.dumps(steps)
    assert steps[0]["ids"] == {"message_id": "m1", "thread_id": "t1"}


def test_lists_and_error_messages_are_removed():
    steps = redact_steps(
        [
            make_step(tool="drive_search", result=[{"id": "f1", "name": "SECRET"}]),
            make_step(status="failed", error="SECRET", error_type="HttpError 403"),
        ]
    )

    assert "SECRET" not in json.dumps(steps)
    assert steps[1]["error_type"] == "HttpError 403"


def test_redacting_twice_changes_nothing():
    once = redact_steps([make_step(arguments={"document_id": "d1"})])

    assert redact_steps(once) == once
