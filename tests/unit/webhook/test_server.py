"""Tests for the webhook receiver server."""

from __future__ import annotations

import json
import socket
import threading
import time

import httpx

from tck.webhook.server import WebhookReceiver, WebhookRequest


class TestWebhookRequest:
    """Tests for WebhookRequest dataclass."""

    def test_json_body_parsed(self) -> None:
        """JSON body is parsed automatically."""
        req = WebhookRequest(
            method="POST",
            path="/webhook",
            headers={},
            body=b'{"task": {"id": "123"}}',
        )
        assert req.json_body == {"task": {"id": "123"}}

    def test_invalid_json_body(self) -> None:
        """Non-JSON body leaves json_body as None."""
        req = WebhookRequest(
            method="POST",
            path="/webhook",
            headers={},
            body=b"not json",
        )
        assert req.json_body is None

    def test_empty_body(self) -> None:
        """Empty body leaves json_body as None."""
        req = WebhookRequest(
            method="POST",
            path="/webhook",
            headers={},
            body=b"",
        )
        assert req.json_body is None


class TestWebhookReceiver:
    """Tests for WebhookReceiver lifecycle and request capture."""

    def test_start_and_stop(self) -> None:
        """Server starts on a random port and stops cleanly."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            assert receiver.port > 0
        finally:
            receiver.stop()

    def test_url(self) -> None:
        """URL includes the correct host and port."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            assert receiver.url() == f"http://localhost:{receiver.port}/webhook"
            assert receiver.url("myhost") == f"http://myhost:{receiver.port}/webhook"
        finally:
            receiver.stop()

    def test_captures_post_request(self) -> None:
        """POST requests are captured with headers and body."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            payload = {"statusUpdate": {"state": "TASK_STATE_COMPLETED"}}
            httpx.post(
                receiver.url(),
                json=payload,
                headers={"Authorization": "Bearer test-token"},
            )
            req = receiver.wait_for_request(timeout=5)
            assert req is not None
            assert req.method == "POST"
            assert req.json_body == payload
            assert req.headers.get("authorization") == "Bearer test-token"
        finally:
            receiver.stop()

    def test_wait_for_request_timeout(self) -> None:
        """wait_for_request returns None on timeout."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            req = receiver.wait_for_request(timeout=0.1)
            assert req is None
        finally:
            receiver.stop()

    def test_clear(self) -> None:
        """clear() discards captured requests."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            httpx.post(receiver.url(), json={"task": {}})
            assert receiver.wait_for_request(timeout=5) is not None

            receiver.clear()
            assert receiver.get_requests() == []
            assert receiver.wait_for_request(timeout=0.1) is None
        finally:
            receiver.stop()

    def test_get_requests_returns_copy(self) -> None:
        """get_requests() returns a snapshot, not a live reference."""
        receiver = WebhookReceiver()
        receiver.start()
        num_requests = 2
        try:
            for _ in range(num_requests):
                httpx.post(receiver.url(), json={"task": {}})
            import time
            time.sleep(0.5)
            requests = receiver.get_requests()
            assert len(requests) == num_requests
            receiver.clear()
            assert len(requests) == num_requests
        finally:
            receiver.stop()

    def test_wait_for_request_consumes(self) -> None:
        """wait_for_request() returns successive requests on each call."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            httpx.post(receiver.url(), json={"first": True})
            httpx.post(receiver.url(), json={"second": True})
            import time
            time.sleep(0.5)
            r1 = receiver.wait_for_request(timeout=5)
            r2 = receiver.wait_for_request(timeout=5)
            assert r1 is not None and r1.json_body == {"first": True}
            assert r2 is not None and r2.json_body == {"second": True}
        finally:
            receiver.stop()

    def test_multiple_requests(self) -> None:
        """Multiple requests are all captured."""
        receiver = WebhookReceiver()
        receiver.start()
        num_requests = 3
        try:
            for i in range(num_requests):
                httpx.post(
                    receiver.url(),
                    content=json.dumps({"index": i}).encode(),
                    headers={"Content-Type": "application/json"},
                )
            import time
            for _ in range(20):
                if len(receiver.get_requests()) == num_requests:
                    break
                time.sleep(0.1)
            requests = receiver.get_requests()
            assert len(requests) == num_requests
            for i, req in enumerate(requests):
                assert req.json_body["index"] == i
        finally:
            receiver.stop()

    def test_wait_for_request_clears_event_on_fast_path(self) -> None:
        """Draining queued requests via the fast path still waits for the next delivery."""
        receiver = WebhookReceiver()
        receiver.record_request(WebhookRequest(method="POST", path="/webhook", headers={}, body=b'{"n": 1}'))
        receiver.record_request(WebhookRequest(method="POST", path="/webhook", headers={}, body=b'{"n": 2}'))

        r1 = receiver.wait_for_request(timeout=1)
        r2 = receiver.wait_for_request(timeout=1)
        assert r1 is not None and r1.json_body == {"n": 1}
        assert r2 is not None and r2.json_body == {"n": 2}

        arrived = threading.Event()

        def _deliver() -> None:
            time.sleep(0.05)
            arrived.set()
            receiver.record_request(WebhookRequest(method="POST", path="/webhook", headers={}, body=b'{"n": 3}'))

        sender = threading.Thread(target=_deliver)
        sender.start()
        try:
            r3 = receiver.wait_for_request(timeout=2)
            assert arrived.is_set()
            assert r3 is not None and r3.json_body == {"n": 3}
        finally:
            sender.join(timeout=2)

    def test_wait_for_request_does_not_return_early_on_stale_event(self) -> None:
        """Even if timeout expires with no queued request, wait_for_request waits the full timeout."""
        receiver = WebhookReceiver()
        receiver.record_request(WebhookRequest(method="POST", path="/webhook", headers={}, body=b'{"n": 1}'))
        assert receiver.wait_for_request(timeout=1) is not None

        min_wait_s = 0.08
        start = time.monotonic()
        assert receiver.wait_for_request(timeout=0.1) is None
        assert (time.monotonic() - start) >= min_wait_s

    def test_negative_content_length_does_not_hang(self) -> None:
        """A negative Content-Length header is treated as an empty body instead of reading to EOF."""
        receiver = WebhookReceiver()
        receiver.start()
        try:
            with socket.create_connection(("127.0.0.1", receiver.port), timeout=2) as sock:
                sock.sendall(
                    b"POST /webhook HTTP/1.1\r\n"
                    b"Host: localhost\r\n"
                    b"Content-Length: -1\r\n"
                    b"Connection: keep-alive\r\n\r\n"
                )
                status_line = sock.recv(1024).splitlines()[0]
            assert b"200" in status_line
            req = receiver.wait_for_request(timeout=2)
            assert req is not None
            assert req.body == b""
        finally:
            receiver.stop()
