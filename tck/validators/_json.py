"""Shared JSON payload extractors and validators.

Both JSON-RPC and HTTP+JSON transports use JSON dicts for responses.
The only difference is envelope unwrapping: JSON-RPC wraps the payload
in ``{"result": ...}``, while HTTP+JSON uses the dict directly.

This module operates on the already-unwrapped ``dict``, so both
transports can delegate here after stripping their envelope.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from tck.requirements.base import TaskStateBinding


# ---------------------------------------------------------------------------
# Response-level extractors (operate on the unwrapped dict)
# ---------------------------------------------------------------------------


def extract_artifacts(result: dict[str, Any]) -> list[Any]:
    """Extract artifacts from an unwrapped SendMessageResponse dict."""
    task = result.get("task", {})
    if isinstance(task, dict):
        artifacts = task.get("artifacts", [])
        return artifacts if isinstance(artifacts, list) else []
    return []


def extract_message(result: dict[str, Any]) -> Any | None:
    """Extract a Message payload from an unwrapped SendMessageResponse dict."""
    return result.get("message")


def extract_history(result: dict[str, Any]) -> list[Any]:
    """Extract history messages from an unwrapped response dict."""
    task = result.get("task", result)
    if isinstance(task, dict):
        history = task.get("history", [])
        return history if isinstance(history, list) else []
    return []


# ---------------------------------------------------------------------------
# Message-level extractors
# ---------------------------------------------------------------------------


def get_message_parts(message: Any) -> list[Any]:
    """Extract parts from a JSON message dict."""
    if isinstance(message, dict):
        parts = message.get("parts", [])
        return parts if isinstance(parts, list) else []
    return []


# ---------------------------------------------------------------------------
# Part-level extractors
# ---------------------------------------------------------------------------


def get_part_type(part: Any) -> str | None:
    """Determine which oneof content variant is set on a Part."""
    if isinstance(part, dict):
        for key in ("text", "raw", "url", "data"):
            if key in part and part[key] is not None:
                return key
    return None


def get_part_text(part: Any) -> str | None:
    """Extract text content from a Part."""
    if isinstance(part, dict):
        return part.get("text")
    return None


def get_part_filename(part: Any) -> str | None:
    """Extract filename from a Part."""
    if isinstance(part, dict):
        return part.get("filename") or None
    return None


def get_part_media_type(part: Any) -> str | None:
    """Extract media type from a Part."""
    if isinstance(part, dict):
        return part.get("mediaType") or None
    return None


def get_part_data(part: Any) -> Any | None:
    """Extract data content from a Part."""
    if isinstance(part, dict):
        return part.get("data")
    return None


# ---------------------------------------------------------------------------
# Artifact-level extractors
# ---------------------------------------------------------------------------


def get_artifact_id(artifact: Any) -> str | None:
    """Extract artifactId from an Artifact."""
    if isinstance(artifact, dict):
        return artifact.get("artifactId") or None
    return None


def get_artifact_parts(artifact: Any) -> list[Any]:
    """Extract parts from an Artifact."""
    if isinstance(artifact, dict):
        parts = artifact.get("parts", [])
        return parts if isinstance(parts, list) else []
    return []


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------


def validate_task_state(
    result: dict[str, Any],
    expected: TaskStateBinding,
    error_prefix: str = "Response",
) -> list[str]:
    """Validate that the task in an unwrapped response dict has the expected state."""
    task = result.get("task")
    if not isinstance(task, dict):
        return [f"{error_prefix} does not contain a task, cannot check state '{expected.json_value}'"]
    status = task.get("status")
    if not isinstance(status, dict):
        return [f"{error_prefix} does not contain a valid task status, cannot check state '{expected.json_value}'"]
    actual = status.get("state", "")
    if actual != expected.json_value:
        return [f"Expected task state '{expected.json_value}' but got '{actual}'"]
    return []


def validate_message_response_contains_field(
    result: dict[str, Any],
    field: str,
    error_prefix: str = "Response",
) -> list[str]:
    """Validate that a field is present in an unwrapped response dict."""
    if "task" in result and result["task"] is not None:
        inner = result["task"]
    elif "message" in result and result["message"] is not None:
        inner = result["message"]
    else:
        inner = result
    if not isinstance(inner, dict):
        return [f"{error_prefix} payload must be a JSON object, cannot check for '{field}'"]
    if inner.get(field) is None:
        return [f"{error_prefix} must include '{field}'"]
    return []
