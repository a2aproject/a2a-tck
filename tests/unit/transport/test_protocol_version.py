"""Unit tests for matching an interface's protocolVersion against the version the TCK sends."""

from __future__ import annotations

from typing import Any

import pytest

from tck.transport._helpers import A2A_VERSION, supports_protocol_version


@pytest.mark.parametrize("protocol_version", ["1.0", "1.0.0", "1.0.1", " 1.0 "])
def test_same_major_minor_is_supported(protocol_version: str) -> None:
    """Patch versions do not affect compatibility (spec Section 3.6)."""
    assert supports_protocol_version(protocol_version, tck_version="1.0")


@pytest.mark.parametrize("protocol_version", ["0.3", "0.3.0", "1.1", "2.0"])
def test_other_major_minor_is_not_supported(protocol_version: str) -> None:
    """An interface for another version would answer VersionNotSupportedError."""
    assert not supports_protocol_version(protocol_version, tck_version="1.0")


@pytest.mark.parametrize("protocol_version", [None, ""])
def test_missing_version_is_supported(protocol_version: Any) -> None:
    """A card without protocolVersion still gets its transports tested."""
    assert supports_protocol_version(protocol_version, tck_version="1.0")


def test_defaults_to_the_version_the_clients_send() -> None:
    """Without tck_version, the comparison uses A2A_VERSION."""
    assert supports_protocol_version(A2A_VERSION)
    assert not supports_protocol_version("0.3")
