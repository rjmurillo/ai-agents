"""JSON records inside JSON strings: `redact_text` keeps the quotes and the fields around a mask."""

from __future__ import annotations

import json

import pytest

from scripts.failure_classifier.workarounds import redact_text
from tests.redaction_test_helpers import VALUE, expect

DEPTHS = pytest.mark.parametrize("depth", [1, 2, 3])


def _nested(record: dict[str, str], depth: int) -> str:
    text = json.dumps(record)
    for _ in range(depth):
        text = json.dumps({"log": text, "level": "info"})
    return text


@DEPTHS
@pytest.mark.parametrize("shape", ["bob@example.com", "ghp_" + "a1" * 12])
def test_a_shape_at_the_start_of_a_string_keeps_both_quotes(shape: str, depth: int) -> None:
    cleaned = redact_text(_nested({"msg": f"{shape} (owner)", "user": "b"}, depth))

    expect(cleaned, _nested({"msg": "[redacted] (owner)", "user": "b"}, depth))
    expect(redact_text(cleaned), cleaned)


@DEPTHS
@pytest.mark.parametrize("value", [f"{VALUE}'", f'{VALUE}"', f'login --password "a {VALUE}"'])
def test_a_value_that_ends_in_a_quote_keeps_the_quotes_around_it(value: str, depth: int) -> None:
    record = {"msg": "bob@example.com logged in", "password": value, "user": "b"}
    masked = {"msg": "[redacted] logged in", "password": "[redacted]", "user": "b"}
    cleaned = redact_text(_nested(record, depth))

    expect(cleaned, _nested(masked, depth))
    expect(redact_text(cleaned), cleaned)


@DEPTHS
@pytest.mark.parametrize("command", ['run --password ""', 'run --token ""', 'password=""'])
def test_a_second_run_keeps_the_field_after_an_empty_value(command: str, depth: int) -> None:
    cleaned = redact_text(_nested({"cmd": command, "user": "bob"}, depth))

    expect(cleaned.count("bob"), 1)
    expect(redact_text(cleaned), cleaned)
