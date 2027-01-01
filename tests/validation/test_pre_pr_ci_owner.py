"""``pre_pr.py --ci-owner`` runs the gates one CI job owns (ADR-135).

- positive: the owner run executes each gate that names the job, and no other.
- negative: a skipped gate, a failed gate, and an unknown owner fail the run.
- edge: a gate with several owners; the same rows skip in the hook.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Import the way production imports (issue #2223), as the registry tests do.
_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import pre_pr
import pre_pr_ci_owner
import pre_pr_sequence

from scripts.validation import run_workflow_local_test
from scripts.validation.evidence import (
    REASON_CI_OWNED,
    REASON_NOT_SELECTED,
    CheckOutcome,
    EvidenceState,
    pre_pr_policy,
)

OWNER = "w.yml job"
Install = Callable[..., list[str]]


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch) -> Install:
    """Replace the registry with fake gates and return the list of gates that ran."""
    monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
    monkeypatch.delenv("QUICK_MODE", raising=False)
    ran: list[str] = []

    def _install(results: dict[str, object] | None = None) -> list[str]:
        owners = {"Mine": OWNER, "Shared": f"other.yml job, {OWNER}", "Theirs": "other.yml job"}
        owners["Local"] = ""

        def _run(name: str) -> object:
            ran.append(name)
            return (results or {}).get(name, True)

        gates = tuple(
            pre_pr_sequence._Gate(name, lambda _r, _a, n=name: _run(n), ci_owned_by=owner)
            for name, owner in owners.items()
        )
        monkeypatch.setattr(pre_pr_sequence, "_SEQUENCE", gates)
        return ran

    return _install


def test_the_owner_run_executes_exactly_the_gates_that_name_it(install: Install) -> None:
    ran = install()
    assert pre_pr.main(["--ci-owner", OWNER]) == 0
    assert ran == ["Mine", "Shared"]


def test_without_the_option_every_gate_runs(install: Install) -> None:
    ran = install()
    assert pre_pr.main([]) == 0
    assert ran == ["Mine", "Shared", "Theirs", "Local"]


def test_a_failed_gate_fails_the_owner_run(install: Install) -> None:
    install({"Mine": False})
    assert pre_pr.main(["--ci-owner", OWNER]) == 1


@pytest.mark.parametrize(("argv", "expected"), [(["--ci-owner", OWNER], 2), ([], 0)])
def test_only_the_owner_run_fails_on_a_skipped_gate(
    install: Install, tmp_path: Path, argv: list[str], expected: int
) -> None:
    """The exit code and the JSON summary give the same verdict."""
    install({"Mine": CheckOutcome.skipped("Mine", reason="tool.absent", detail="no tool")})
    summary = tmp_path / "summary.json"
    assert pre_pr.main([*argv, "--summary-json", str(summary)]) == expected
    written = json.loads(summary.read_text(encoding="utf-8"))
    assert written["exit_code"] == expected
    assert [row["validator"] for row in written["rejected"]] == (["Mine"] if expected else [])


def test_the_owner_policy_drops_only_the_skip_exceptions() -> None:
    base = pre_pr_policy()
    strict = pre_pr_ci_owner.owner_policy(OWNER, base)
    assert any(EvidenceState.SKIP in exception.states for exception in base.exceptions)
    assert not any(EvidenceState.SKIP in exception.states for exception in strict.exceptions)
    kept = {(e.validator, state) for e in base.exceptions for state in e.states}
    dropped = kept - {(e.validator, state) for e in strict.exceptions for state in e.states}
    assert {state for _validator, state in dropped} == {EvidenceState.SKIP}
    assert pre_pr_ci_owner.owner_policy("", base) is base


def test_the_hook_marker_cannot_turn_the_owner_run_green(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran = install()
    monkeypatch.setenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, "1")
    assert pre_pr.main(["--ci-owner", OWNER]) == 2
    assert ran == []


def test_an_unknown_owner_is_a_usage_error(install: Install) -> None:
    ran = install()
    with pytest.raises(SystemExit) as error:
        pre_pr.main(["--ci-owner", "w.yml renamed"])
    assert error.value.code == 2
    assert ran == []


def test_the_real_job_is_a_known_owner() -> None:
    assert pre_pr_sequence.CI_GATES_JOB in pre_pr_ci_owner.known_owners()


def test_hook_and_owner_run_split_the_registry_without_a_gap() -> None:
    """Each row the hook skips for CI is a row the named owner selects."""
    hook = argparse.Namespace(quick=False, ci_owner="")
    for gate in pre_pr_sequence._SEQUENCE:
        if pre_pr_sequence.skip_reason(gate, hook, fast_stage_ran=True) != REASON_CI_OWNED:
            continue
        owners = pre_pr_sequence.ci_owners(gate)
        assert owners, gate.name
        for owner in owners:
            args = argparse.Namespace(quick=False, ci_owner=owner)
            assert pre_pr_sequence.skip_reason(gate, args, fast_stage_ran=False) == ""
        other = argparse.Namespace(quick=False, ci_owner="no.yml such")
        reason = pre_pr_sequence.skip_reason(gate, other, fast_stage_ran=False)
        assert reason == REASON_NOT_SELECTED


def test_a_local_full_act_run_does_not_repeat_the_moved_gates() -> None:
    """A push that edits two workflows runs act on pytest.yml; the job stays out of it."""
    workflow, _, job = pre_pr_sequence.CI_GATES_JOB.partition(" ")
    path = f".github/workflows/{workflow}"
    warnings: list[str] = []

    full = run_workflow_local_test._act_job_filters(REPO_ROOT, path, warnings, full_stage=True)

    assert full, "pytest.yml still has other jobs to run"
    assert ["-j", job] not in full
    assert any(f"job {job}: skipped" in warning for warning in warnings)
