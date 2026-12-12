"""Unit tests for matching an interface's protocolVersion against the version the TCK sends."""

from __future__ import annotations

from typing import Any

import pytest

from tck.transport._helpers import A2A_VERSION, supports_protocol_version


@pytest.mark.parametrize("protocol_version", ["1.0", "1.0.0", "1.0.1", " 1.0 "])
def test_same_major_minor_is_supported(protocol_version: str) -> None:
    """Patch versions do not affect compatibility (spec Section 3.6)."""
    assert supports_protocol_version(protocol_version, tck_version="1.0")


@pytest.mark.parametrize("protocol_version", ["1.1", "1.1.0", "1.2"])
def test_later_minor_of_same_major_is_supported(protocol_version: str) -> None:
    """An interface declares the latest minor it supports per major (a2a.proto)."""
    assert supports_protocol_version(protocol_version, tck_version="1.0")


def test_minor_is_compared_as_a_number() -> None:
    """1.10 is a later minor than 1.9."""
    assert supports_protocol_version("1.10", tck_version="1.9")


def test_earlier_minor_is_not_supported() -> None:
    """An interface declared for 1.0 does not serve 1.1 requests."""
    assert not supports_protocol_version("1.0", tck_version="1.1")


@pytest.mark.parametrize("protocol_version", ["0.3", "0.3.0", "2.0"])
def test_other_major_is_not_supported(protocol_version: str) -> None:
    """An interface for another major would answer VersionNotSupportedError."""
    assert not supports_protocol_version(protocol_version, tck_version="1.0")


@pytest.mark.parametrize(("protocol_version", "expected"), [("0.3", True), ("0.4", False)])
def test_pre_1_0_minor_must_match(protocol_version: str, expected: bool) -> None:
    """0.x minors may break compatibility, so they must match exactly."""
    assert supports_protocol_version(protocol_version, tck_version="0.3") is expected


@pytest.mark.parametrize("protocol_version", ["1", "v1.0", "latest"])
def test_unparseable_version_is_not_supported(protocol_version: str) -> None:
    """A version without a numeric Major.Minor cannot be matched."""
    assert not supports_protocol_version(protocol_version, tck_version="1.0")


@pytest.mark.parametrize("protocol_version", [None, ""])
def test_missing_version_is_supported(protocol_version: Any) -> None:
    """A card without protocolVersion still gets its transports tested."""
    assert supports_protocol_version(protocol_version, tck_version="1.0")


def test_defaults_to_the_version_the_clients_send() -> None:
    """Without tck_version, the comparison uses A2A_VERSION."""
    assert supports_protocol_version(A2A_VERSION)
    assert not supports_protocol_version("0.3")
