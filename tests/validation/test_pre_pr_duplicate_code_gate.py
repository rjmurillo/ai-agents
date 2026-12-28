"""Pre-PR reports a missing jscpd runner as BLOCKED, not as a clone (issue #7811)."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from scripts.validation.evidence import CheckOutcome, EvidenceState
from scripts.validation.pre_pr import main

# Production imports the runner modules by bare name, so patch those copies.
checks_ci_parity: Any = sys.modules["checks_ci_parity"]
checks_duplicate_code: Any = sys.modules["checks_duplicate_code"]
pre_pr_sequence: Any = sys.modules["pre_pr_sequence"]

_GATE = "Python Duplicate Code Detection"
_CHECKER = "scripts/validation/check_duplicate_code.py"


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with the checker, a resolvable base ref, and no jscpd."""
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    checker = tmp_path / _CHECKER
    checker.parent.mkdir(parents=True)
    checker.write_text("", encoding="utf-8")
    monkeypatch.setattr(checks_duplicate_code, "require_base_ref", lambda *_args: "origin/main")
    return tmp_path


def _install_runner(root: Path) -> None:
    runner = root / "node_modules" / "jscpd" / "run-jscpd.js"
    runner.parent.mkdir(parents=True)
    runner.write_text("", encoding="utf-8")


def test_a_missing_runner_is_blocked_and_names_the_fix(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: Any) -> str:
        pytest.fail("the gate refreshed the base ref before it checked the runner")

    monkeypatch.setattr(checks_duplicate_code, "require_base_ref", refuse)
    outcome = checks_duplicate_code.validate_duplicate_code(checkout)
    assert isinstance(outcome, CheckOutcome)
    assert outcome.state is EvidenceState.BLOCKED
    assert outcome.reason == "jscpd.missing"
    assert "npm ci --ignore-scripts" in outcome.detail


@pytest.mark.parametrize(("exit_code", "passed"), [(0, True), (1, False), (2, False), (3, False)])
def test_an_installed_runner_keeps_the_verdict_of_the_checker(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int, *, passed: bool
) -> None:
    _install_runner(checkout)
    monkeypatch.setattr(checks_ci_parity, "_run_subprocess", lambda *_a, **_k: (exit_code, "", ""))
    assert checks_duplicate_code.validate_duplicate_code(checkout) is passed


def test_a_deleted_checker_still_fails(checkout: Path) -> None:
    (checkout / _CHECKER).unlink()
    assert checks_duplicate_code.validate_duplicate_code(checkout) is False


@pytest.mark.parametrize(
    ("installed", "checker_exit", "push_exit", "shown"),
    [
        pytest.param(False, 0, 3, f"[BLOCKED] {_GATE}", id="no-runner"),
        pytest.param(True, 1, 1, f"[FAIL] {_GATE}", id="new-clone"),
        pytest.param(True, 0, 0, f"[PASS] {_GATE}", id="clean"),
    ],
)
def test_the_run_stops_for_a_missing_runner_and_for_a_clone(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    installed: bool,
    checker_exit: int,
    push_exit: int,
    shown: str,
) -> None:
    if installed:
        _install_runner(checkout)
    monkeypatch.setattr(
        checks_ci_parity, "_run_subprocess", lambda *_a, **_k: (checker_exit, "", "")
    )
    gate = next(gate for gate in pre_pr_sequence._SEQUENCE if gate.name == _GATE)
    alone = (replace(gate, run=lambda _root, args: gate.run(checkout, args)),)
    with patch("pre_pr_sequence._SEQUENCE", new=alone):
        assert main([]) == push_exit
    assert shown in capsys.readouterr().out
