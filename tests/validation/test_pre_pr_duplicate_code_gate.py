"""Pre-PR reports a missing jscpd runner as BLOCKED, not as a clone (issue #7811)."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, NamedTuple
from unittest.mock import patch

import pytest

from scripts.validation.evidence import CheckOutcome, EvidenceState
from scripts.validation.pre_pr import main, run_all_validations
from scripts.validation.subprocess_runner import run_subprocess
from tests.lib.expectations import expect, expect_equal

# Production imports the runner modules by bare name, so patch those copies.
checks_ci_parity: Any = sys.modules["checks_ci_parity"]
checks_duplicate_code: Any = sys.modules["checks_duplicate_code"]

_GATE = "Python Duplicate Code Detection"
_CHECKER = "scripts/validation/check_duplicate_code.py"
_DELETED_CHECKER_VERDICT = False
_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "validation"
# ``None`` makes each import of the checker fail, as it does after a branch deletes the file.
_WITHOUT_CHECKER = """
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
sys.modules["check_duplicate_code"] = None
sys.modules["scripts.validation.check_duplicate_code"] = None
import pre_pr
import checks_duplicate_code

checks_duplicate_code.require_base_ref = lambda *_args: "origin/main"
print("verdict:", checks_duplicate_code.validate_duplicate_code(Path(sys.argv[2])))
"""


class _Run(NamedTuple):
    """One state of a checkout, and what a pre-PR run of the gate reports for it."""

    installed: bool
    checker_exit: int
    push_exit: int
    shown: str


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with the checker, a resolvable base ref, and no jscpd.

    Returns:
        The checkout root.
    """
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
    def refuse(_repo_root: Path, _label: str) -> str:
        pytest.fail("the gate refreshed the base ref before it checked the runner")

    monkeypatch.setattr(checks_duplicate_code, "require_base_ref", refuse)
    outcome = checks_duplicate_code.validate_duplicate_code(checkout)
    expect(isinstance(outcome, CheckOutcome), f"not a typed outcome: {outcome!r}")
    expect(outcome.state is EvidenceState.BLOCKED, f"state is {outcome.state}, not BLOCKED")
    expect_equal(outcome.reason, "tool.absent")
    expect("npm ci --ignore-scripts" in outcome.detail, f"no fix named in: {outcome.detail!r}")


@pytest.mark.parametrize(("exit_code", "passed"), [(0, True), (1, False), (2, False), (3, False)])
def test_an_installed_runner_keeps_the_verdict_of_the_checker(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int, *, passed: bool
) -> None:
    _install_runner(checkout)
    monkeypatch.setattr(checks_ci_parity, "_run_subprocess", lambda *_a, **_k: (exit_code, "", ""))
    verdict = checks_duplicate_code.validate_duplicate_code(checkout)
    expect(verdict is passed, f"checker exit {exit_code} gave {verdict!r}, not {passed}")


def test_a_deleted_checker_still_fails(checkout: Path) -> None:
    (checkout / _CHECKER).unlink()
    verdict = checks_duplicate_code.validate_duplicate_code(checkout)
    expect(verdict is _DELETED_CHECKER_VERDICT, f"a deleted checker gave {verdict!r}")


def test_pre_pr_starts_without_the_checker_and_fails_the_gate(checkout: Path) -> None:
    (checkout / _CHECKER).unlink()
    command = [sys.executable, "-c", _WITHOUT_CHECKER, str(_SCRIPTS), str(checkout)]
    code, out, err = run_subprocess(command, timeout=60)
    expect(code == 0, f"pre_pr.py did not start: {err}")
    expect(f"[FAIL] {_CHECKER} is missing" in out, f"no reason given: {out}")
    expect("verdict: False" in out, f"the gate did not fail: {out}")


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            _Run(installed=False, checker_exit=0, push_exit=3, shown=f"[BLOCKED] {_GATE}"),
            id="no-runner",
        ),
        pytest.param(
            _Run(installed=True, checker_exit=1, push_exit=1, shown=f"[FAIL] {_GATE}"),
            id="new-clone",
        ),
        pytest.param(
            _Run(installed=True, checker_exit=0, push_exit=0, shown=f"[PASS] {_GATE}"), id="clean"
        ),
    ],
)
def test_the_run_stops_for_a_missing_runner_and_for_a_clone(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: _Run,
) -> None:
    if case.installed:
        _install_runner(checkout)
    monkeypatch.setattr(
        checks_ci_parity, "_run_subprocess", lambda *_a, **_k: (case.checker_exit, "", "")
    )
    sequence = run_all_validations.__globals__["_SEQUENCE"]
    gate = next(gate for gate in sequence if gate.name == _GATE)
    alone = (replace(gate, run=lambda _root, args: gate.run(checkout, args)),)
    with patch("pre_pr_sequence._SEQUENCE", new=alone):
        expect_equal(main([]), case.push_exit)
    out = capsys.readouterr().out
    expect(case.shown in out, f"{case.shown!r} not in output: {out}")
