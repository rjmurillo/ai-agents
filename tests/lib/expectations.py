"""Failure helpers for tests that must not add ``assert`` statements.

The whole-tree count ratchets block a new ``assert``. A test calls these
helpers, which fail the running test through ``pytest.fail``.
"""

from __future__ import annotations

from typing import TypeVar

import pytest

_T = TypeVar("_T")


def expect(condition, message: str) -> None:
    """Fail the running test with ``message`` unless the truth value of ``condition`` is true."""
    if not condition:
        pytest.fail(message)


def expect_equal(actual: _T, expected: _T) -> None:
    """Fail the running test unless the two values are equal, and show both."""
    if actual != expected:
        pytest.fail(f"{actual!r} != {expected!r}")


def expect_in(part: str, text: str) -> None:
    """Fail the running test unless ``part`` is in ``text``, and show both."""
    expect(part in text, f"{part!r} is not in: {text}")


def expect_not_in(part: str, text: str) -> None:
    """Fail the running test when ``part`` is in ``text``, and show both."""
    expect(part not in text, f"{part!r} is in: {text}")
