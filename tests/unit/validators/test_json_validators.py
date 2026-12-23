"""Unit tests for shared JSON payload extractors and validators."""

from __future__ import annotations

import pytest

from tck.requirements.base import TASK_STATE_COMPLETED
from tck.validators import _json


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        ({"text": ""}, "text"),
        ({"text": "hello"}, "text"),
        ({"raw": ""}, "raw"),
        ({"url": ""}, "url"),
        ({"data": {}}, "data"),
        ({"data": []}, "data"),
        ({"data": 0}, "data"),
        ({"data": False}, "data"),
        ({"data": None}, None),
        ({"text": None, "data": {"ok": True}}, "data"),
        ({}, None),
        ("not-a-dict", None),
    ],
)
def test_get_part_type_checks_presence_not_truthiness(part: object, expected: str | None) -> None:
    """Falsy ProtoJSON oneof values must still report their variant name."""
    assert _json.get_part_type(part) == expected


@pytest.mark.parametrize(
    ("payload", "extractor"),
    [
        ({"task": {"artifacts": None}}, _json.extract_artifacts),
        ({"task": {"artifacts": "bad"}}, _json.extract_artifacts),
        ({"task": {"history": None}}, _json.extract_history),
        ({"task": {"history": "bad"}}, _json.extract_history),
        ({"parts": None}, _json.get_message_parts),
        ({"parts": "bad"}, _json.get_message_parts),
        ({"parts": None}, _json.get_artifact_parts),
        ({"parts": {"k": "v"}}, _json.get_artifact_parts),
    ],
)
def test_list_extractors_return_empty_list_for_non_list_fields(
    payload: dict[str, object], extractor: object,
) -> None:
    """List extractors must return [] rather than None or strings."""
    assert callable(extractor)
    assert extractor(payload) == []


@pytest.mark.parametrize("status", [None, "completed", [], 42])
def test_validate_task_state_handles_non_object_status(status: object) -> None:
    """Non-object task.status values must produce a validation error instead of raising."""
    errors = _json.validate_task_state({"task": {"status": status}}, TASK_STATE_COMPLETED)
    assert errors == [
        f"Response does not contain a valid task status, cannot check state '{TASK_STATE_COMPLETED.json_value}'",
    ]


def test_validate_task_state_matches_completed() -> None:
    """Valid completed task status passes validation."""
    assert _json.validate_task_state(
        {"task": {"status": {"state": TASK_STATE_COMPLETED.json_value}}},
        TASK_STATE_COMPLETED,
    ) == []


@pytest.mark.parametrize(
    "result",
    [
        {"task": "bad"},
        {"message": ["bad"]},
        {"task": 123},
    ],
)
def test_validate_message_response_contains_field_handles_non_object_payload(
    result: dict[str, object],
) -> None:
    """Non-object task/message payloads must produce a validation error instead of raising."""
    errors = _json.validate_message_response_contains_field(result, "contextId")
    assert errors == ["Response payload must be a JSON object, cannot check for 'contextId'"]


def test_validate_message_response_contains_field_does_not_leak_across_empty_task() -> None:
    """An empty task dict must not fall through to top-level response fields."""
    errors = _json.validate_message_response_contains_field(
        {"task": {}, "contextId": "ctx-top-level"},
        "contextId",
    )
    assert errors == ["Response must include 'contextId'"]


def test_validate_message_response_contains_field_falls_back_when_task_is_none() -> None:
    """Null task selects message, and direct task/message dicts still work."""
    assert _json.validate_message_response_contains_field(
        {"task": None, "message": {"contextId": "ctx-msg"}},
        "contextId",
    ) == []
    assert _json.validate_message_response_contains_field(
        {"contextId": "ctx-direct"},
        "contextId",
    ) == []
