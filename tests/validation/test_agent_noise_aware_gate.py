"""The noise-aware agent regression gate (ADR-057 Amendment 2026-12-08).

Unit tests drive `compare_noise_aware` with case counts. End-to-end tests run the repository
check on a throwaway repository, so the routing (agent non-security tier only) and the floor
read from the deciding receipt are tested through the real entry point.
"""

from __future__ import annotations

import copy
import importlib
import json
from typing import TYPE_CHECKING, Any, cast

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

    from skill_rewrite_case_stats import CaseStats

cs = importlib.import_module("skill_rewrite_case_stats")
FLOOR = 0.125
Sides = dict[str, "CaseStats"]


def _stats(passes: int, runs: int = 3) -> CaseStats:
    return cs.CaseStats(passes, runs, ())


def _sides(n: int = 8) -> tuple[Sides, Sides]:
    return {f"S{i}": _stats(3) for i in range(n)}, {f"S{i}": _stats(3) for i in range(n)}


def _expect(*, ok: bool, result: str) -> None:
    if not ok:
        pytest.fail(f"unexpected result: {result}")


def test_an_unchanged_agent_passes() -> None:
    b, a = _sides()
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok=(result["verdict"], result["notes"]) == ("PASS", []), result=str(result))


def test_a_flaky_baseline_case_that_flakes_again_is_a_note() -> None:
    """The rule that blocked every same-agent pair in the A3 replay now reports only."""
    b, a = _sides()
    b["S0"], a["S0"] = _stats(2), _stats(1)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    notes = " ".join(result["notes"])
    _expect(ok=result["verdict"] == "PASS", result=str(result))
    _expect(ok="flake above 40%: S0" in notes, result=str(result))
    _expect(ok="S0 fails or is unstable" in notes, result=str(result))


def test_a_baseline_failing_case_is_a_note() -> None:
    b, a = _sides()
    b["S0"], a["S0"] = _stats(0), _stats(1)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok=result["verdict"] == "PASS", result=str(result))
    _expect(ok=result["regressions"] == [], result=str(result))


def test_a_flip_on_a_fully_stable_case_blocks() -> None:
    b, a = _sides()
    a["S0"] = _stats(1)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok=result["verdict"] == "FAIL", result=str(result))
    _expect(ok=result["regressions"] == ["S0"], result=str(result))
    _expect(ok="flip pass to fail: S0" in result["reasons"], result=str(result))


def test_a_drop_to_two_of_three_on_a_stable_case_does_not_flip() -> None:
    b, a = _sides()
    a["S0"] = _stats(2)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok=result["verdict"] == "PASS", result=str(result))


def test_a_mean_drop_above_the_floor_blocks() -> None:
    """Three stable cases at 2 of 3 drop the mean by 1/8; two flaky cases add the rest."""
    b, a = _sides()
    b["S6"], b["S7"] = _stats(2), _stats(2)
    a |= {c: _stats(2) for c in ("S0", "S1", "S2")}
    a["S6"], a["S7"] = _stats(1), _stats(1)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok=result["verdict"] == "FAIL", result=str(result))
    _expect(ok="above the noise floor 0.1250" in " ".join(result["reasons"]), result=str(result))


@pytest.mark.parametrize(("floor", "verdict"), [(0.125, "PASS"), (0.12, "FAIL")])
def test_a_drop_equal_to_the_floor_passes(floor: float, verdict: str) -> None:
    b, a = _sides()
    b["S6"], b["S7"] = _stats(2), _stats(2)
    a["S6"], a["S7"] = _stats(0), _stats(1)
    # drop = (2/3 + 2/3 - 0 - 1/3) / 8 = 0.125 exactly
    result = cs.compare_noise_aware(b, a, 3, floor)
    _expect(ok=result["verdict"] == verdict, result=str(result))


def test_too_few_after_runs_block() -> None:
    b, a = _sides()
    a["S0"] = _stats(2, 2)
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok="scored fewer than 3 after runs: S0" in result["reasons"], result=str(result))


def test_a_majority_unstable_baseline_is_inconclusive() -> None:
    b, a = _sides(4)
    b |= {c: _stats(2) for c in ("S0", "S1", "S2")}
    result = cs.compare_noise_aware(b, a, 3, FLOOR)
    _expect(ok="stable baseline" in result["reasons"][0], result=str(result))


def test_the_old_gate_still_blocks_the_same_noise() -> None:
    """Negative control: `compare`, used for skills and the security tier, is unchanged."""
    b, a = _sides()
    b["S0"], a["S0"] = _stats(2), _stats(1)
    result = cs.compare(b, a, 3, security=False)
    _expect(ok=result["verdict"] == "FAIL", result=str(result))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def _with(agg: dict[str, Json], case: int, passes: list[bool]) -> dict[str, Json]:
    """*agg* with the rx grader of case S<case> set per run to *passes*.

    Returns:
        A changed deep copy.
    """
    out: Any = copy.deepcopy(agg)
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
    return cast("dict[str, Json]", out)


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
    trust: Json = {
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
    trust: Json = {"floor": block, "probe": {"passed": True}, "oracle": {"ok": True}}
    _evidence(repo, _agg(1), trust=trust)
    code, out = _run(repo, capsys)
    if code != 1 or "trust.floor.floor is not a number in (0, 0.1]: None" not in out:
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize("passes", [4, 5])
def test_a_tier_drop_next_to_an_agent_edit_is_blocked(
    repo: Path, capsys: pytest.CaptureFixture[str], passes: int
) -> None:
    """Bundled tier removal blocks even when the strict comparison passes."""
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    git(repo, "checkout", "-q", "main")
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security tier")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "-q", "--no-edit", "main")
    write(repo, f"{CASES}/split.json", json.dumps({"splits": {"all": ids}}))
    commit(repo, "drop the tier")
    _edit_agent(repo, EDITED)
    outcomes = [True] * passes + [False] * (5 - passes)
    base = _with(_agg(0, 5), 1, outcomes)
    cand = _with(_agg(1, 5), 1, outcomes)
    _evidence(repo, cand, base=base)
    code, out = _run(repo, capsys)
    _expect(ok=code == 1 and "security tier removal requires a separate PR" in out, result=out)
    _expect(
        ok=("security tier needs 100% passes: verdict-S1" in out) == (False in outcomes), result=out
    )


@pytest.mark.parametrize(
    ("tier", "shown"),
    [("Security", "'Security'"), (["security"], "['security']")],
)
def test_an_unknown_tier_blocks(
    repo: Path,
    capsys: pytest.CaptureFixture[str],
    tier: Json,
    shown: str,
) -> None:
    """A typo or a list blocks with a finding; a list does not raise on the set test."""
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": tier, "splits": {"all": ids}}))
    commit(repo, "typo tier")
    _edit_agent(repo, EDITED)
    _evidence(repo, _agg(1))
    code, out = _run(repo, capsys)
    if code != 1 or f'tier must be "security" or absent: {shown}' not in out:
        pytest.fail(f"exit {code}\n{out}")
