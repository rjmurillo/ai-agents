"""``pre_pr_sequence.skip_reason``: one skip policy, with a reason code for each skip.

The planner (``pre_pr_jobs``) and the loop both read it. The loop records the
reason that it returns.

Coverage:

- positive: a quick-mode skip returns ``REASON_QUICK_MODE``, and the loop
  passes it to the runner as a skip.
- negative: the loop does not record a reason that it does not know as a
  quick-mode skip. The gate runs.
- edge: a gate that nothing skips returns an empty reason.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.validation.evidence import REASON_QUICK_MODE
from scripts.validation.pre_pr_state import ValidationState
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr_sequence


def _passes(_repo_root: Path, _args: argparse.Namespace) -> bool:
    return True


def _recorded_skips(monkeypatch: pytest.MonkeyPatch, *, quick: bool) -> list[tuple[str, bool]]:
    calls: list[tuple[str, bool]] = []

    def run(
        name: str, _state: ValidationState, _callback: Callable[[], bool], *, skip: bool = False
    ) -> bool:
        calls.append((name, skip))
        return True

    gates = (pre_pr_sequence.Gate("Slow Gate", _passes, skip_when_quick=True),)
    monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", gates)
    monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
    args = argparse.Namespace(quick=quick)
    pre_pr_sequence.run_all_validations(REPO_ROOT, args, ValidationState(), run)
    return calls


def test_a_quick_skip_returns_the_quick_mode_reason() -> None:
    gate = pre_pr_sequence.Gate("Slow Gate", _passes, skip_when_quick=True)
    args = argparse.Namespace(quick=True)

    expect_equal(pre_pr_sequence.skip_reason(gate, args, fast_stage_ran=False), REASON_QUICK_MODE)


def test_a_gate_that_nothing_skips_has_an_empty_reason() -> None:
    gate = pre_pr_sequence.Gate("Slow Gate", _passes, skip_when_quick=True)
    args = argparse.Namespace(quick=False)

    expect_equal(pre_pr_sequence.skip_reason(gate, args, fast_stage_ran=True), "")


def test_the_loop_passes_a_quick_skip_to_the_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    expect_equal(_recorded_skips(monkeypatch, quick=True), [("Slow Gate", True)])


def test_the_loop_runs_a_gate_whose_skip_reason_it_does_not_know(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pre_pr_sequence, "skip_reason", lambda *_args, **_kwargs: "policy.later")

    expect_equal(_recorded_skips(monkeypatch, quick=True), [("Slow Gate", False)])
