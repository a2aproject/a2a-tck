"""Regression tests for malformed JSON-RPC responses in JsonRpcClient."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from tck.transport.jsonrpc_client import JsonRpcClient, JsonRpcResponse


_STATUS_BAD_GATEWAY = 502
_TASK_NOT_FOUND_CODE = -32001


def _client_returning(monkeypatch: pytest.MonkeyPatch, handler: Any) -> JsonRpcClient:
    """Create a JsonRpcClient backed by an in-process httpx.MockTransport."""
    real_client = httpx.Client

    def _mock_client(**kwargs: Any) -> httpx.Client:
        return real_client(**kwargs, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(httpx, "Client", _mock_client)
    return JsonRpcClient("http://example.test")


@pytest.mark.parametrize(
    ("error_value", "expected_error"),
    [
        ("bad request", "bad request"),
        (None, "None"),
        (500, "500"),
        (["invalid"], "['invalid']"),
    ],
)
def test_non_object_error_does_not_crash(error_value: Any, expected_error: str) -> None:
    """Non-object JSON-RPC error values must not raise AttributeError."""
    response = JsonRpcResponse(
        transport="jsonrpc",
        success=False,
        raw_response={"jsonrpc": "2.0", "id": 1, "error": error_value},
    )

    assert response.error == expected_error
    assert response.error_code is None


@pytest.mark.parametrize(
    ("response_kwargs", "expected_raw"),
    [
        ({"content": b"null", "headers": {"Content-Type": "application/json"}}, None),
        ({"json": 123}, 123),
        ({"json": "oops"}, "oops"),
        ({"json": []}, []),
    ],
)
def test_call_rejects_non_object_json_body(
    monkeypatch: pytest.MonkeyPatch,
    response_kwargs: dict[str, Any],
    expected_raw: Any,
) -> None:
    """Non-object JSON bodies must fail cleanly instead of raising TypeError or passing."""
    client = _client_returning(monkeypatch, lambda _req: httpx.Response(200, **response_kwargs))
    try:
        response = client.send_message(message={"role": "user", "parts": []})
    finally:
        client.close()

    assert response.success is False
    assert response.raw_response == expected_raw
    assert response.error_code is None


def test_call_handles_non_json_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-JSON bodies (e.g. HTML gateway errors) must not raise JSONDecodeError."""
    client = _client_returning(
        monkeypatch,
        lambda _req: httpx.Response(_STATUS_BAD_GATEWAY, text="<html>Bad Gateway</html>"),
    )
    try:
        response = client.send_message(message={"role": "user", "parts": []})
    finally:
        client.close()

    assert response.success is False
    assert response.status_code == _STATUS_BAD_GATEWAY
    assert response.raw_response == "<html>Bad Gateway</html>"
    assert response.error == "<html>Bad Gateway</html>"
    assert response.error_code is None


def test_call_preserves_object_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Normal JSON-RPC error objects continue to expose message and code."""
    err_client = _client_returning(
        monkeypatch,
        lambda _req: httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "error": {"code": _TASK_NOT_FOUND_CODE, "message": "not found"}},
        ),
    )
    try:
        err_resp = err_client.send_message(message={"role": "user", "parts": []})
    finally:
        err_client.close()

    assert err_resp.success is False
    assert err_resp.error == "not found"
    assert err_resp.error_code == _TASK_NOT_FOUND_CODE


def test_call_preserves_success_object(monkeypatch: pytest.MonkeyPatch) -> None:
    """Normal JSON-RPC success objects continue to expose task fields."""
    ok_client = _client_returning(
        monkeypatch,
        lambda _req: httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 2, "result": {"task": {"id": "t-1"}}},
        ),
    )
    try:
        ok_resp = ok_client.send_message(message={"role": "user", "parts": []})
    finally:
        ok_client.close()

    assert ok_resp.success is True
    assert ok_resp.task_id == "t-1"
    assert ok_resp.error is None
    assert ok_resp.error_code is None
