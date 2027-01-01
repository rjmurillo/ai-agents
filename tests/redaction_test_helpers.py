"""Shared values and checks for the tests of the two ``name=value`` redactors."""

from __future__ import annotations

from typing import TypeVar

import pytest

from scripts.failure_classifier.workarounds import redact_text
from scripts.redact_secrets import redact_ci_sink

T = TypeVar("T")

VALUE = "Xk9vvTail"
OTHER = "Qa1zzHead"
# The punctuation keeps the rule for emails from masking what the URL rule leaves.
SECRET = f"{OTHER}!$@{VALUE}"
MASKS = ["******", "***"]


def sink_text(text: str, *, names_on: bool = True) -> str:
    return redact_ci_sink(text, redact_assignments=names_on).text


REDACTORS = [
    pytest.param(sink_text, id="redact_ci_sink"),
    pytest.param(redact_text, id="redact_text"),
]


def expect(actual: T, expected: T) -> None:
    if actual != expected:
        pytest.fail(f"got {actual!r}, expected {expected!r}")


def expect_in(actual: T, options: list[T]) -> None:
    if actual not in options:
        pytest.fail(f"got {actual!r}, expected one of {options!r}")


def expect_masked(cleaned: str) -> None:
    expect([part for part in (VALUE, OTHER) if part in cleaned], [])
