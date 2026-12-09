"""The noise-aware agent regression gate (ADR-057 Amendment 2026-12-08).

Unit tests drive `compare_noise_aware` with case counts. End-to-end tests run the repository
check on a throwaway repository, so the routing (agent non-security tier only) and the floor
read from the deciding receipt are tested through the real entry point.
"""

from __future__ import annotations

import copy
import importlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import commit, git, write
from tests.validation.test_agent_evidence_gate import _evidence
from tests.validation.test_agent_rewrite_gate import (
    CASES,
    EDITED,
    Json,
    _agg,
    _edit_agent,
    _run,
    make_repo,
)

if TYPE_CHECKING:
    from pathlib import Path

cs = importlib.import_module("skill_rewrite_case_stats")
FLOOR = 0.125


def _stats(passes: int, runs: int = 3) -> object:
    return cs.CaseStats(passes, runs, ())


def _sides(n: int = 8) -> tuple[dict, dict]:
    return {f"S{i}": _stats(3) for i in range(n)}, {f"S{i}": _stats(3) for i in range(n)}


class TestCompareNoiseAware:
    def test_an_unchanged_agent_passes(self) -> None:
        b, a = _sides()
        result = cs.compare_noise_aware(b, a, 3, FLOOR)
        assert (result["verdict"], result["notes"]) == ("PASS", [])

    def test_a_flaky_baseline_case_that_flakes_again_is_a_note(self) -> None:
        """The rule that blocked every same-agent pair in the A3 replay now reports only."""
        b, a = _sides()
        b["S0"], a["S0"] = _stats(2), _stats(1)
        result = cs.compare_noise_aware(b, a, 3, FLOOR)
        assert result["verdict"] == "PASS"
        notes = " ".join(result["notes"])
        assert "flake above 40%: S0" in notes and "S0 fails or is unstable" in notes

    def test_a_baseline_failing_case_is_a_note(self) -> None:
        b, a = _sides()
        b["S0"], a["S0"] = _stats(0), _stats(1)
        result = cs.compare_noise_aware(b, a, 3, FLOOR)
        assert result["verdict"] == "PASS" and result["regressions"] == []

    def test_a_flip_on_a_fully_stable_case_blocks(self) -> None:
        b, a = _sides()
        a["S0"] = _stats(1)
        result = cs.compare_noise_aware(b, a, 3, FLOOR)
        assert result["verdict"] == "FAIL" and result["regressions"] == ["S0"]
        assert "flip pass to fail: S0" in result["reasons"]

    def test_a_drop_to_two_of_three_on_a_stable_case_does_not_flip(self) -> None:
        b, a = _sides()
        a["S0"] = _stats(2)
        assert cs.compare_noise_aware(b, a, 3, FLOOR)["verdict"] == "PASS"

    def test_a_mean_drop_above_the_floor_blocks(self) -> None:
        """Three stable cases at 2 of 3 drop the mean by 1/8; two flaky cases add the rest."""
        b, a = _sides()
        b["S6"], b["S7"] = _stats(2), _stats(2)
        for c in ("S0", "S1", "S2"):
            a[c] = _stats(2)
        a["S6"], a["S7"] = _stats(1), _stats(1)
        result = cs.compare_noise_aware(b, a, 3, FLOOR)
        assert result["verdict"] == "FAIL"
        assert "above the noise floor 0.1250" in " ".join(result["reasons"])

    @pytest.mark.parametrize(("floor", "verdict"), [(0.125, "PASS"), (0.12, "FAIL")])
    def test_a_drop_equal_to_the_floor_passes(self, floor: float, verdict: str) -> None:
        b, a = _sides()
        b["S6"], b["S7"] = _stats(2), _stats(2)
        a["S6"], a["S7"] = _stats(0), _stats(1)
        # drop = (2/3 + 2/3 - 0 - 1/3) / 8 = 0.125 exactly
        assert cs.compare_noise_aware(b, a, 3, floor)["verdict"] == verdict

    def test_too_few_after_runs_block(self) -> None:
        b, a = _sides()
        a["S0"] = _stats(2, 2)
        assert (
            "scored fewer than 3 after runs: S0"
            in cs.compare_noise_aware(b, a, 3, FLOOR)["reasons"]
        )

    def test_a_majority_unstable_baseline_is_inconclusive(self) -> None:
        b, a = _sides(4)
        for c in ("S0", "S1", "S2"):
            b[c] = _stats(2)
        assert "stable baseline" in cs.compare_noise_aware(b, a, 3, FLOOR)["reasons"][0]

    def test_the_old_gate_still_blocks_the_same_noise(self) -> None:
        """Negative control: `compare`, used for skills and the security tier, is unchanged."""
        b, a = _sides()
        b["S0"], a["S0"] = _stats(2), _stats(1)
        assert cs.compare(b, a, 3, False)["verdict"] == "FAIL"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def _with(agg: dict[str, Json], case: int, passes: list[bool]) -> dict[str, Json]:
    """*agg* with the rx grader of case S<case> set per run to *passes*.

    Returns:
        A changed deep copy.
    """
    out = copy.deepcopy(agg)
    row = out["cases"][case - 1]
    runs = []
    for ok in passes:
        run = copy.deepcopy(row["arms"]["with"][0])
        run["graders"][0]["passed"] = ok
        runs.append(run)
    row["arms"]["with"] = runs
    # The gate recomputes the headline: mean over cases of the mean run score (2 graders).
    per_case = [
        sum(sum(g["passed"] for g in r["graders"]) / 2 for r in c["arms"]["with"])
        / len(c["arms"]["with"])
        for c in out["cases"]
    ]
    out["aggregates"]["overallScore"] = sum(per_case) / len(per_case)
    return out


def test_noise_on_a_flaky_case_no_longer_blocks_an_agent(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    base = _with(_agg(0), 1, [True, True, False])
    cand = _with(_agg(1), 1, [True, False, False])
    _evidence(repo, cand, base=base)
    code, out = _run(repo, capsys)
    if code != 0 or "note (does not block): flake above 40%: verdict-S1" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_flip_still_blocks_an_agent(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo, _with(_agg(1), 1, [True, False, False]))
    code, out = _run(repo, capsys)
    if code != 1 or "flip pass to fail: verdict-S1" not in out:
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize(
    "floor", [None, 0, 1, "0.1", True, -0.1, 0.11, 0.99, float("nan"), float("inf")]
)
def test_a_missing_or_bad_floor_blocks_an_agent(
    repo: Path, capsys: pytest.CaptureFixture[str], floor: Json
) -> None:
    _edit_agent(repo, EDITED)
    trust = {
        "floor": {"valid": True, "floor": floor},
        "probe": {"passed": True},
        "oracle": {"ok": True},
    }
    _evidence(repo, _agg(1), trust=trust)
    code, out = _run(repo, capsys)
    if code != 1 or "trust.floor.floor is not a number in (0, 0.1]" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_the_security_tier_keeps_the_strict_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security tier")
    _edit_agent(repo, EDITED)
    base = _with(_agg(0, 5), 1, [True] * 4 + [False])
    cand = _with(_agg(1, 5), 1, [True] * 4 + [False])
    _evidence(repo, cand, base=base)
    code, out = _run(repo, capsys)
    if code != 1 or "security tier needs 100% passes: verdict-S1" not in out:
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize("block", [None, 0.1, "x", []])
def test_a_floor_block_that_is_not_an_object_blocks_an_agent(
    repo: Path, capsys: pytest.CaptureFixture[str], block: Json
) -> None:
    """The gate reports a malformed floor block; it does not raise."""
    _edit_agent(repo, EDITED)
    trust = {"floor": block, "probe": {"passed": True}, "oracle": {"ok": True}}
    _evidence(repo, _agg(1), trust=trust)
    code, out = _run(repo, capsys)
    if code != 1 or "trust.floor.floor is not a number in (0, 0.1]: None" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_tier_drop_next_to_an_agent_edit_keeps_the_strict_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The merge base tier binds: removing it in the PR does not route to the lenient gate."""
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    git(repo, "checkout", "-q", "main")
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security tier")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "-q", "--no-edit", "main")
    write(repo, f"{CASES}/split.json", json.dumps({"splits": {"all": ids}}))
    commit(repo, "drop the tier")
    _edit_agent(repo, EDITED)
    base = _with(_agg(0, 5), 1, [True] * 4 + [False])
    cand = _with(_agg(1, 5), 1, [True] * 4 + [False])
    _evidence(repo, cand, base=base)
    code, out = _run(repo, capsys)
    if code != 1 or "security tier needs 100% passes: verdict-S1" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_an_unknown_tier_blocks(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "Security", "splits": {"all": ids}}))
    commit(repo, "typo tier")
    _edit_agent(repo, EDITED)
    _evidence(repo, _agg(1))
    code, out = _run(repo, capsys)
    if code != 1 or "tier must be \"security\" or absent: 'Security'" not in out:
        pytest.fail(f"exit {code}\n{out}")
