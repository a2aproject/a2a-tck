"""Tests for the JSON Schema validator."""

from __future__ import annotations

import json

from pathlib import Path
from unittest.mock import Mock

import pytest

from tck.reporting.collector import CompatibilityCollector
from tck.requirements.registry import get_requirement_by_id
from tck.transport.http_json_client import HttpJsonResponse
from tck.validators.json_schema import JSONSchemaValidator, ValidationResult
from tck.validators.jsonrpc.response_validator import JsonRpcResponseValidator
from tests.compatibility.core_operations import test_requirements as requirement_checks


@pytest.fixture
def schema_path() -> Path:
    """Get the path to the a2a.json schema."""
    return Path(__file__).parent.parent.parent.parent / "specification" / "a2a.json"


@pytest.fixture
def validator(schema_path: Path) -> JSONSchemaValidator:
    """Create a JSONSchemaValidator instance."""
    return JSONSchemaValidator(schema_path)


class TestValidationResult:
    """Tests for the ValidationResult dataclass."""

    def test_valid_result(self) -> None:
        """Test creating a valid result."""
        result = ValidationResult(valid=True, errors=[], schema_ref="Task")
        assert result.valid is True
        assert result.errors == []
        assert result.schema_ref == "Task"

    def test_invalid_result(self) -> None:
        """Test creating an invalid result with errors."""
        result = ValidationResult(
            valid=False,
            errors=["$.status: 'invalid' is not valid"],
            schema_ref="Task",
        )
        assert result.valid is False
        assert len(result.errors) == 1
        assert result.schema_ref == "Task"

    def test_default_values(self) -> None:
        """Test default values for errors and schema_ref."""
        result = ValidationResult(valid=True)
        assert result.errors == []
        assert result.schema_ref == ""


class TestJSONSchemaValidatorInit:
    """Tests for JSONSchemaValidator initialization."""

    def test_loads_schema(self, schema_path: Path) -> None:
        """Test that the schema is loaded without errors."""
        validator = JSONSchemaValidator(schema_path)
        # Verify the validator is functional by checking it can validate
        result = validator.validate({"id": "task-1", "context_id": "ctx-1", "status": {}}, "Task")
        assert result is not None

    def test_file_not_found(self, tmp_path: Path) -> None:
        """Test that FileNotFoundError is raised for missing schema."""
        with pytest.raises(FileNotFoundError):
            JSONSchemaValidator(tmp_path / "nonexistent.json")

    def test_invalid_json(self, tmp_path: Path) -> None:
        """Test that JSONDecodeError is raised for invalid JSON."""
        invalid_json = tmp_path / "invalid.json"
        invalid_json.write_text("{ invalid json }")
        with pytest.raises(json.JSONDecodeError):
            JSONSchemaValidator(invalid_json)

    def test_partial_schema(self, tmp_path: Path) -> None:
        """Do not impose the bundled proto on a different Task definition."""
        schema = {
            "title": "A2A Protocol Schemas",
            "version": "v1",
            "definitions": {"Task": {"type": "object", "properties": {"id": {"type": "string"}}}},
        }
        path = tmp_path / "schema.json"
        path.write_text(json.dumps(schema))
        assert JSONSchemaValidator(path).validate({"id": "t"}, "Task").valid


class TestJSONSchemaValidatorValidate:
    """Tests for the validate method."""

    def test_valid_task(self, validator: JSONSchemaValidator) -> None:
        """Test validating a valid Task object."""
        task = {
            "id": "task-123",
            "contextId": "ctx-456",
            "status": {
                "state": "TASK_STATE_WORKING",
            },
        }
        result = validator.validate(task, "Task")
        assert result.valid is True
        assert result.errors == []
        assert result.schema_ref == "Task"

    def test_valid_agent_card(self, validator: JSONSchemaValidator) -> None:
        """Test validating a valid Agent Card object."""
        agent_card = {
            "name": "Test Agent",
            "description": "A test agent",
            "version": "1.0.0",
        }
        result = validator.validate(agent_card, "Agent Card")
        assert result.valid is True
        assert result.errors == []

    def test_invalid_task_extra_property(self, validator: JSONSchemaValidator) -> None:
        """Test that additional properties are rejected."""
        task = {
            "id": "task-123",
            "unknownField": "should fail",
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        assert len(result.errors) >= 1
        # Check that error mentions the unknown field
        assert any("unknownField" in error for error in result.errors)

    def test_invalid_type(self, validator: JSONSchemaValidator) -> None:
        """Test that wrong types are rejected."""
        task = {
            "id": 123,  # Should be string
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        assert any("id" in error for error in result.errors)

    def test_collects_multiple_errors(self, validator: JSONSchemaValidator) -> None:
        """Test that all errors are collected, not just the first."""
        task = {
            "id": 123,  # Wrong type
            "contextId": 456,  # Wrong type
            "unknownField": "extra",  # Additional property
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        # Should have multiple errors
        min_expected_errors = 2
        assert len(result.errors) >= min_expected_errors

    def test_error_includes_json_path(self, validator: JSONSchemaValidator) -> None:
        """Test that errors include JSON path."""
        task = {
            "id": 123,  # Wrong type
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        # Check that path notation is used
        assert any("$.id" in error or "$['id']" in error for error in result.errors)

    def test_nested_error_path(self, validator: JSONSchemaValidator) -> None:
        """Test that nested errors have correct JSON paths."""
        task = {
            "id": "task-123",
            "status": {
                "state": "invalid_state",  # Invalid state value
            },
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        # Should reference the nested path
        assert any("status" in error for error in result.errors)

    def test_array_error_path(self, validator: JSONSchemaValidator) -> None:
        """Test that array errors have correct JSON paths with indices."""
        task = {
            "id": "task-123",
            "artifacts": [
                {"name": "valid"},
                {"name": 123},  # Invalid type in array
            ],
        }
        result = validator.validate(task, "Task")
        assert result.valid is False
        # Should reference the array index
        error_text = " ".join(result.errors)
        assert "artifacts" in error_text

    def test_unknown_schema_ref(self, validator: JSONSchemaValidator) -> None:
        """Test that unknown schema references return error."""
        result = validator.validate({}, "NonExistentType")
        assert result.valid is False
        assert any("Unknown schema reference" in error for error in result.errors)


class TestSendMessageResponse:
    """Validate the same nested definitions used by both JSON bindings."""

    @pytest.mark.parametrize("requirement_id", ["CORE-SEND-001", "CORE-MULTI-003"])
    def test_runner_rejects_missing_task_id(self, validator: JSONSchemaValidator, requirement_id: str) -> None:
        """A successful transport response must still reach schema validation."""
        payload = {"task": {"status": {"state": "TASK_STATE_WORKING"}}}
        client = Mock(transport="http_json")
        client.send_message.return_value = HttpJsonResponse(transport="http_json", success=True, raw_response=payload)
        collector = CompatibilityCollector()
        with pytest.raises(AssertionError, match="required property"):
            requirement_checks.test_must_requirement(
                "http_json", get_requirement_by_id(requirement_id), {"http_json": client}, {"http_json": validator}, collector, {}
            )
        result, = collector.get_results()
        assert not result.passed and not result.skipped
        assert any(error.startswith("$.task:") for error in result.errors)

    @pytest.mark.parametrize(
        ("payload", "path"),
        [
            ({}, "$:"),
            (
                {
                    "task": {"id": "t", "status": {"state": "TASK_STATE_WORKING"}},
                    "message": {"messageId": "m", "role": "ROLE_AGENT", "parts": [{"text": "ok"}]},
                },
                "$:",
            ),
            ({"task": {"status": {"state": "TASK_STATE_WORKING"}}}, "$.task:"),
            ({"task": {"id": "t"}}, "$.task:"),
            ({"task": {"id": "t", "status": {}}}, "$.task.status:"),
            ({"message": {"role": "ROLE_AGENT", "parts": [{"text": "ok"}]}}, "$.message:"),
            ({"message": {"messageId": "m", "parts": [{"text": "ok"}]}}, "$.message:"),
            ({"message": {"messageId": "m", "role": "ROLE_AGENT"}}, "$.message:"),
            ({"message": {"messageId": "m", "role": "ROLE_AGENT", "parts": []}}, "$.message.parts:"),
        ],
    )
    def test_incomplete_or_ambiguous_payload(self, validator: JSONSchemaValidator, payload: dict, path: str) -> None:
        """Report missing fields and ambiguous results at their JSON path."""
        result = validator.validate(payload, "Send Message Response")
        assert not result.valid
        assert any(error.startswith(path) for error in result.errors)

    @pytest.mark.parametrize(
        ("artifact", "path"),
        [
            ({"parts": [{"text": "ok"}]}, "$.task.artifacts[0]:"),
            ({"artifactId": "a"}, "$.task.artifacts[0]:"),
            ({"artifactId": "a", "parts": []}, "$.task.artifacts[0].parts:"),
            ({"artifactId": "a", "parts": [{"filename": "file"}]}, "$.task.artifacts[0].parts[0]:"),
            ({"artifactId": "a", "parts": [{"text": "a", "url": "https://example.org"}]}, "$.task.artifacts[0].parts[0]:"),
            ({"artifactId": "a", "parts": [{"text": "", "data": None}]}, "$.task.artifacts[0].parts[0]:"),
        ],
    )
    def test_nested_artifact(self, validator: JSONSchemaValidator, artifact: dict, path: str) -> None:
        """Keep the original path through the JSON-RPC envelope."""
        task = {"id": "t", "status": {"state": "TASK_STATE_COMPLETED"}, "artifacts": [artifact]}
        response = {"jsonrpc": "2.0", "id": 1, "result": {"task": task}}
        result = JsonRpcResponseValidator(validator).validate(response, "Send Message Response")
        assert not result.valid
        assert any(error.startswith(path) for error in result.errors)

    def test_oneof_checks_keys_not_truthiness(self, validator: JSONSchemaValidator) -> None:
        """A single content field may hold a falsy value or arbitrary structured data."""
        message = {
            "messageId": "m",
            "contextId": "ctx",
            "role": "ROLE_AGENT",
            "parts": [
                {"text": ""},
                {"raw": "YQ==", "mediaType": "text/plain"},
                {"url": "https://example.org"},
                {"data": False},
                {"data": None},
                {"data": {"Task": {}, "task": {}, "text": "a", "url": "b", "data": None}},
            ],
        }
        result = validator.validate({"message": message}, "Send Message Response")
        assert result.valid, result.errors


class TestSchemaRefFormats:
    """Tests for different schema reference formats."""

    def test_definition_name(self, validator: JSONSchemaValidator) -> None:
        """Test using direct definition name."""
        result = validator.validate({"id": "123", "status": {"state": "TASK_STATE_WORKING"}}, "Task")
        assert result.valid is True

    def test_full_ref_format(self, validator: JSONSchemaValidator) -> None:
        """Test using #/definitions/... format."""
        result = validator.validate({"id": "123", "status": {"state": "TASK_STATE_WORKING"}}, "#/definitions/Task")
        assert result.valid is True

    def test_defs_format(self, validator: JSONSchemaValidator) -> None:
        """Test using #/$defs/... format (alias)."""
        result = validator.validate({"id": "123", "status": {"state": "TASK_STATE_WORKING"}}, "#/$defs/Task")
        assert result.valid is True

    def test_space_in_name(self, validator: JSONSchemaValidator) -> None:
        """Test definition names with spaces."""
        result = validator.validate({"name": "Test"}, "Agent Card")
        assert result.valid is True

    def test_camelcase_to_spaces(self, validator: JSONSchemaValidator) -> None:
        """Test that CamelCase is converted to space-separated."""
        # "TaskStatus" should find "Task Status"
        result = validator.validate({"state": "TASK_STATE_COMPLETED"}, "TaskStatus")
        assert result.valid is True


class TestGetDefinitionNames:
    """Tests for get_definition_names method."""

    def test_returns_list(self, validator: JSONSchemaValidator) -> None:
        """Test that definition names are returned as a list."""
        names = validator.get_definition_names()
        assert isinstance(names, list)
        assert len(names) > 0

    def test_contains_expected_definitions(self, validator: JSONSchemaValidator) -> None:
        """Test that expected definitions are present."""
        names = validator.get_definition_names()
        assert "Task" in names
        assert "Agent Card" in names
        assert "Message" in names


class TestRefResolution:
    """Tests for $ref resolution."""

    def test_resolves_nested_refs(self, validator: JSONSchemaValidator) -> None:
        """Test that nested $refs are resolved correctly."""
        # Task contains status which refs TaskStatus
        task = {
            "id": "task-123",
            "status": {
                "state": "TASK_STATE_COMPLETED",
            },
        }
        result = validator.validate(task, "Task")
        assert result.valid is True

    def test_resolves_array_item_refs(self, validator: JSONSchemaValidator) -> None:
        """Test that $refs in array items are resolved."""
        # Task.artifacts refs Artifact
        task = {
            "id": "task-123",
            "status": {"state": "TASK_STATE_COMPLETED"},
            "artifacts": [
                {
                    "artifactId": "artifact-1",
                    "name": "output",
                    "parts": [{"text": "done"}],
                },
            ],
        }
        result = validator.validate(task, "Task")
        assert result.valid is True


class TestAllowAdditionalProperties:
    """Tests for the allow_additional parameter."""

    def test_extra_fields_accepted(self, validator: JSONSchemaValidator) -> None:
        """Additional properties pass when allow_additional=True."""
        agent_card = {
            "name": "Test Agent",
            "description": "A test agent",
            "version": "1.0.0",
            "x-custom-extension": "hello",
        }
        result = validator.validate(agent_card, "Agent Card", allow_additional=True)
        assert result.valid is True
        assert result.errors == []

    def test_extra_fields_rejected_by_default(self, validator: JSONSchemaValidator) -> None:
        """Additional properties still fail without allow_additional."""
        agent_card = {
            "name": "Test Agent",
            "description": "A test agent",
            "version": "1.0.0",
            "x-custom-extension": "hello",
        }
        result = validator.validate(agent_card, "Agent Card")
        assert result.valid is False
        assert any("x-custom-extension" in e for e in result.errors)

    def test_type_errors_still_caught(self, validator: JSONSchemaValidator) -> None:
        """Type errors are still reported even with allow_additional=True."""
        agent_card = {
            "name": 123,  # Should be string
            "description": "A test agent",
            "version": "1.0.0",
        }
        result = validator.validate(agent_card, "Agent Card", allow_additional=True)
        assert result.valid is False
        assert any("name" in e for e in result.errors)

    def test_nested_extra_fields_accepted(self, validator: JSONSchemaValidator) -> None:
        """Additional properties in nested objects pass with allow_additional=True."""
        task = {
            "id": "task-123",
            "status": {
                "state": "TASK_STATE_WORKING",
                "x-extra": "value",
            },
            "x-top-level-extra": True,
        }
        result = validator.validate(task, "Task", allow_additional=True)
        assert result.valid is True
        assert result.errors == []
