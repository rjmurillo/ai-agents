"""Two edges of the gateway redaction that a review of PR #8600 found (issue #7647)."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from tests.eval._credential_test_support import reset_cache
from tests.eval._gateway_test_support import clear_claude_env, export_gateway
from tests.eval.test_durable_routing_gateway import _routing_run
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

redaction = sys.modules["eval_transport.redaction"]


@pytest.mark.parametrize("first", ["b", "f", "n", "r", "t", "u00e9", "x"])
@pytest.mark.parametrize("slash", ["%2F", "%2f", r"\/", "/"])
def test_a_backslash_before_an_encoded_token_hides_nothing(first: str, slash: str) -> None:
    env = {"ANTHROPIC_AUTH_TOKEN": f"{first}ew/token-key"}

    seen = redaction.redact_gateway_secrets(f"path \\{first}ew{slash}token-key end", env)

    expect_equal(seen, "path \\[redacted] end")


def test_a_status_word_stays_when_a_header_value_equals_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear_claude_env(monkeypatch)
    reset_cache()
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-eval-state: ACCEPTED")
    grade = {"changed_paths": ["src/ACCEPTED.py"]}

    _, row = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude"], grades=(grade,))

    expect_equal(row["status"], "ACCEPTED")
    expect_equal(row["grades"], [{"changed_paths": ["src/[redacted].py"]}])


def test_only_a_fixed_word_stays_under_a_status_key(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_claude_env(monkeypatch)
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: Secret-Key-1, x-state: ACCEPTED")

    seen = redaction.redact_gateway_values({"status": "Secret-Key-1", "reason": "ACCEPTED"})

    expect_equal(seen, {"status": "[redacted]", "reason": "[redacted]"})
