"""Outcomes of the plugin-cli-smoke preset: success, skips, forks, failed legs."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation.smoke_result import main
from tests.lib.smoke_result_env import FORK_MESSAGE, apply_green

Capsys = pytest.CaptureFixture[str]

SUCCESS = "CLI smoke passed for every leg that ran."
NO_CHANGE = "No smoke path changed; CLI smoke legs skipped."


@pytest.fixture
def run_preset(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: Capsys):
    """Run the preset with every job green except the given overrides."""
    apply_green(monkeypatch, tmp_path)

    def _run(**overrides: str) -> tuple[int, str]:
        for key, value in overrides.items():
            monkeypatch.setenv(key, value)
        rc = main(["--preset", "plugin-cli-smoke"])
        return rc, capsys.readouterr().out

    return _run


@pytest.mark.parametrize(
    ("overrides", "rc", "out"),
    [
        ({}, 0, SUCCESS),
        ({"RUN": "false", "AUTHORIZE_RESULT": "skipped"}, 0, NO_CHANGE),
    ],
    ids=["all-green", "no-smoke-path"],
)
def test_passing_outcomes_print_one_line(
    run_preset, overrides: dict[str, str], rc: int, out: str
) -> None:
    code, text = run_preset(**overrides)
    assert (code, text.strip()) == (rc, out)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {"RUN": "false", "CHANGES_RESULT": "failure"},
            "::error::Smoke path filter result: failure",
        ),
        (
            {
                "TRUSTED": "false",
                "CODEX_RESULT": "skipped",
                "HOOKS_RESULT": "skipped",
                "PI_RESULT": "skipped",
                "COPILOT_RESULT": "skipped",
                "CLAUDE_PLUGIN_RESULT": "skipped",
                "HERMES_RESULT": "skipped",
                "GROK_RESULT": "skipped",
            },
            f"::error::{FORK_MESSAGE}",
        ),
        ({"CODEX_RESULT": "failure"}, "[CODEX_RESULT=failure]"),
        ({"HOOKS_RESULT": "failure"}, "[HOOKS_RESULT=failure]"),
        ({"HOOKS_RESULT": "skipped"}, "[HOOKS_RESULT=skipped]"),
        ({"PI_RESULT": "failure"}, "[PI_RESULT=failure]"),
        ({"PI_RESULT": "skipped"}, "[PI_RESULT=skipped]"),
        ({"COPILOT_RESULT": "failure"}, "[COPILOT_RESULT=failure]"),
        ({"COPILOT_RESULT": "skipped"}, "[COPILOT_RESULT=skipped]"),
        ({"CLAUDE_PLUGIN_RESULT": "failure"}, "[CLAUDE_PLUGIN_RESULT=failure]"),
        ({"CLAUDE_PLUGIN_RESULT": "skipped"}, "[CLAUDE_PLUGIN_RESULT=skipped]"),
        ({"HERMES_RESULT": "failure"}, "[HERMES_RESULT=failure]"),
        ({"HERMES_RESULT": "skipped"}, "[HERMES_RESULT=skipped]"),
        ({"GROK_RESULT": "failure"}, "[GROK_RESULT=failure]"),
        ({"GROK_RESULT": "skipped"}, "[GROK_RESULT=skipped]"),
    ],
    ids=[
        "broken-filter",
        "fork",
        "codex-leg-failed",
        "hooks-leg-failed",
        "hooks-leg-skipped",
        "pi-leg-failed",
        "pi-leg-skipped",
        "copilot-leg-failed",
        "copilot-leg-skipped",
        "claude-plugin-leg-failed",
        "claude-plugin-leg-skipped",
        "hermes-leg-failed",
        "hermes-leg-skipped",
        "grok-leg-failed",
        "grok-leg-skipped",
    ],
)
def test_failing_outcomes_exit_1_and_name_the_cause(
    run_preset, overrides: dict[str, str], expected: str
) -> None:
    code, text = run_preset(**overrides)
    assert code == 1
    assert expected in text


def test_fork_message_stays_quiet_when_authorize_failed(run_preset) -> None:
    code, text = run_preset(AUTHORIZE_RESULT="failure", TRUSTED="false")
    assert code == 1
    assert "Untrusted context" not in text
