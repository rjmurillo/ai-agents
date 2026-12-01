"""Check helpers that fail a test without the assert statement."""

from __future__ import annotations

from typing import Any

# Any value a test checks or compares.
_Value = Any


def require(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.

    Raises:
        AssertionError: When condition is falsy.
    """
    if not condition:
        raise AssertionError(message)


def require_equal(actual: _Value, expected: _Value) -> None:
    """Fail the test unless actual equals expected.

    Args:
        actual: The observed value.
        expected: The value the test expects.
    """
    require(actual == expected, f"expected {actual!r} to equal {expected!r}")
