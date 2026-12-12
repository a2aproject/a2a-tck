"""Shared helpers for A2A transport clients."""

from __future__ import annotations

import json

from typing import TYPE_CHECKING, Any, Iterator


if TYPE_CHECKING:
    import httpx

A2A_VERSION_HEADER = "A2A-Version"
A2A_VERSION = "1.0"


def _major_minor(version: Any) -> tuple[int, int] | None:
    """Parse ``Major.Minor`` from a version string, ignoring the patch; None if it does not parse."""
    major, _, rest = str(version).strip().partition(".")
    try:
        return int(major), int(rest.partition(".")[0])
    except ValueError:
        return None


def supports_protocol_version(protocol_version: Any, tck_version: str = A2A_VERSION) -> bool:
    """Return whether an interface's ``protocolVersion`` can serve the version the TCK sends.

    Versions are compared on ``Major.Minor`` (spec Section 3.6). An interface declares
    the latest minor it supports per major (``AgentInterface.protocol_version`` in
    a2a.proto), so from 1.x on any declared minor at or above the TCK's is accepted.
    0.x minors must match exactly. An interface that declares no version is accepted,
    so its transport is still tested.
    """
    if not protocol_version:
        return True
    declared = _major_minor(protocol_version)
    requested = _major_minor(tck_version)
    if declared is None or requested is None or declared[0] != requested[0]:
        return False
    if declared[0] == 0:
        return declared[1] == requested[1]
    return declared[1] >= requested[1]


def _build_params(**kwargs: Any) -> dict:
    """Build a params dict, omitting None values."""
    return {k: v for k, v in kwargs.items() if v is not None}


def _stream_sse(response: httpx.Response) -> Iterator[dict]:
    """Yield parsed SSE events from a streaming httpx response.

    Reads the response body incrementally so that events are available
    as soon as they arrive rather than waiting for the stream to close.
    """
    for raw_line in response.iter_lines():
        line = raw_line.strip()
        if line.startswith("data:"):
            data = line[len("data:"):].strip()
            if data:
                yield json.loads(data)
