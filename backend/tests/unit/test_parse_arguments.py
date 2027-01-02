# backend/tests/unit/test_parse_arguments.py
import pytest

from app.ai.provider import parse_arguments


@pytest.mark.parametrize("raw", ['{"query": "resume"}', {"query": "resume"}])
def test_reads_a_json_string_or_an_object(raw):
    assert parse_arguments(raw) == {"query": "resume"}


@pytest.mark.parametrize("raw", ['{"query": "res', "", "[1, 2]", None, 5])
def test_unreadable_arguments_become_empty(raw):
    assert parse_arguments(raw) == {}
