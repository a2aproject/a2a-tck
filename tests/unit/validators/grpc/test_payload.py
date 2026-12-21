"""Unit tests for gRPC payload oneof handling."""

from __future__ import annotations

from types import SimpleNamespace

from specification.generated import a2a_pb2
from tck.requirements.base import TASK_STATE_COMPLETED
from tck.validators.grpc.payload import (
    validate_message_response_contains_field,
    validate_task_state,
)


def test_validate_task_state_respects_payload_oneof() -> None:
    """Reject empty or message-only SendMessageResponse envelopes while allowing direct Task protos."""
    empty = SimpleNamespace(raw_response=a2a_pb2.SendMessageResponse())
    message_only = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            message=a2a_pb2.Message(message_id="m1"),
        ),
    )
    completed_task = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            task=a2a_pb2.Task(
                id="t1",
                status=a2a_pb2.TaskStatus(state=a2a_pb2.TASK_STATE_COMPLETED),
            ),
        ),
    )
    direct_task = SimpleNamespace(
        raw_response=a2a_pb2.Task(
            id="t1",
            status=a2a_pb2.TaskStatus(state=a2a_pb2.TASK_STATE_COMPLETED),
        ),
    )

    expected_error = ["Response does not contain a task, cannot check state 'TASK_STATE_COMPLETED'"]
    assert validate_task_state(empty, TASK_STATE_COMPLETED) == expected_error
    assert validate_task_state(message_only, TASK_STATE_COMPLETED) == expected_error
    assert validate_task_state(completed_task, TASK_STATE_COMPLETED) == []
    assert validate_task_state(direct_task, TASK_STATE_COMPLETED) == []


def test_validate_message_response_contains_field_respects_payload_oneof() -> None:
    """Check the active oneof payload and reject empty proto3 string defaults."""
    empty = SimpleNamespace(raw_response=a2a_pb2.SendMessageResponse())
    message_without_context = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            message=a2a_pb2.Message(message_id="m1"),
        ),
    )
    message_with_context = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            message=a2a_pb2.Message(message_id="m1", context_id="ctx-msg"),
        ),
    )
    task_without_context = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            task=a2a_pb2.Task(id="t1"),
        ),
    )
    task_with_context = SimpleNamespace(
        raw_response=a2a_pb2.SendMessageResponse(
            task=a2a_pb2.Task(id="t1", context_id="ctx-task"),
        ),
    )
    direct_message_without_context = SimpleNamespace(
        raw_response=a2a_pb2.Message(message_id="m1"),
    )
    direct_message_with_context = SimpleNamespace(
        raw_response=a2a_pb2.Message(message_id="m1", context_id="ctx-direct"),
    )

    missing = ["Response must include 'context_id'"]
    assert validate_message_response_contains_field(empty, "context_id") == missing
    assert validate_message_response_contains_field(message_without_context, "context_id") == missing
    assert validate_message_response_contains_field(message_with_context, "context_id") == []
    assert validate_message_response_contains_field(task_without_context, "context_id") == missing
    assert validate_message_response_contains_field(task_with_context, "context_id") == []
    assert validate_message_response_contains_field(direct_message_without_context, "context_id") == missing
    assert validate_message_response_contains_field(direct_message_with_context, "context_id") == []
