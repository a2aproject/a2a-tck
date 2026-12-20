"""Tests for the JSON-RPC response envelope validator."""

from __future__ import annotations

from typing import Any

import pytest

from tck.validators.json_schema import ValidationResult
from tck.validators.jsonrpc.response_validator import JsonRpcResponseValidator


class _AcceptAllSchemaValidator:
    def validate(self, payload: Any, schema_ref: str) -> ValidationResult:
        return ValidationResult(valid=True, errors=[], schema_ref=schema_ref)


def test_error_object_reports_code_and_message() -> None:
    """Object error payloads keep reporting code and message details."""
    validator = JsonRpcResponseValidator(_AcceptAllSchemaValidator())  # type: ignore[arg-type]
    result = validator.validate(
        {"jsonrpc": "2.0", "id": 1, "error": {"code": -32001, "message": "Task not found"}},
        "Task",
    )
    assert result.valid is False
    assert result.schema_ref == "Task"
    assert result.errors == ["$.error: JSON-RPC error response (code=-32001, message='Task not found')"]


@pytest.mark.parametrize("error_value", ["boom", None, [], 42])
def test_non_object_error_does_not_crash(error_value: object) -> None:
    """Malformed JSON-RPC responses with a non-dict error field return an invalid result."""
    validator = JsonRpcResponseValidator(_AcceptAllSchemaValidator())  # type: ignore[arg-type]
    result = validator.validate({"jsonrpc": "2.0", "id": 1, "error": error_value}, "Task")
    assert result.valid is False
    assert result.schema_ref == "Task"
    assert len(result.errors) == 1
    assert "$.error:" in result.errors[0]
    assert repr(error_value) in result.errors[0]
