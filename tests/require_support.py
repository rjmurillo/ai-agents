"""Check helpers that fail a test without the assert statement."""

from __future__ import annotations


def require(condition: object, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.

    Raises:
        AssertionError: When condition is falsy.
    """
    if not condition:
        raise AssertionError(message)


def require_equal(actual: object, expected: object) -> None:
    """Fail the test unless actual equals expected.

    Args:
        actual: The observed value.
        expected: The value the test expects.
    """
    require(actual == expected, f"expected {actual!r} to equal {expected!r}")
