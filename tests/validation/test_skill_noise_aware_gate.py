"""The noise-aware regression gate for skill trees (ADR-057 Amendment 2026-12-12).

The tests run the repository check on a throwaway repository, so the routing (non-security
skill trees use `compare_noise_aware`, security-tier skill trees keep `compare` with strict
scoring) and the floor read from the deciding receipt go through the real entry point.
"""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import (
    CASES,
    EVID,
    aggregate,
    cases_mod,
    commit,
    commit_evidence,
    driver_change,
    expect_clean,
    expect_findings,
    extra_pass,
    on_main,
    repo,
    run,
    skills_mod,
    write,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.test_agent_rewrite_gate import Json

__all__ = ["repo"]

stats_mod = importlib.import_module("skill_rewrite_case_stats")

IDS = [f"S{i}" for i in range(1, 9)]
FIVE_PASSES = dict(zip(IDS, ["PPPPP"] * len(IDS), strict=True))
UNSTABLE_NOTE = "note (does not block): S1 fails or is unstable on the baseline"
STRICT_REASON = "S1 fails or is unstable on the baseline, so it must pass every scored after run"


def _trust(floor: Json) -> Json:
    return {
        "floor": {"valid": True, "floor": floor},
        "probe": {"passed": True},
        "oracle": {"ok": True},
    }


def _security_tier(root: Path) -> None:
    """Commit a security-tier split on main, then rebuild the feature branch from it."""
    on_main(
        root,
        {f"{CASES}/split.json": json.dumps({"tier": "security", "splits": {"all": IDS}})},
        "tier",
    )


def test_an_unstable_baseline_case_that_stays_unstable_is_a_note(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The #7586 pass 3 shape: one case scores 2 of 3 on the baseline and on the candidate."""
    driver_change(repo)
    commit_evidence(repo, before={"S1": "PPF"}, after={"S1": "PFP"})
    code, out = run(repo, capsys)
    expect_clean(code, out)
    if UNSTABLE_NOTE not in out or STRICT_REASON in out:
        pytest.fail(out)


def test_a_flip_on_a_stable_case_still_blocks_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "PFF"})
    code, out = run(repo, capsys)
    expect_findings(code, out, "flip pass to fail: S1")


def test_a_mean_drop_above_the_floor_blocks_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Three stable cases at 2 of 3 drop the mean pass rate by 1/8, above the 0.1 floor."""
    driver_change(repo)
    commit_evidence(repo, after={"S1": "PPF", "S2": "PFP", "S3": "FPP"})
    code, out = run(repo, capsys)
    expect_findings(
        code, out, "mean pass rate drops 0.1250, above the noise floor 0.1000", absent=("flip",)
    )


def test_a_mean_drop_at_or_below_the_floor_passes_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two stable cases at 2 of 3 drop the mean by 1/12; the old gate blocked the score drop."""
    driver_change(repo)
    commit_evidence(repo, after={"S1": "PPF", "S2": "PFP"})
    code, out = run(repo, capsys)
    expect_clean(code, out)


@pytest.mark.parametrize("floor", [None, 0, 1, "0.1", True, -0.1, 0.11, float("inf")])
def test_a_missing_or_bad_floor_blocks_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str], floor: Json
) -> None:
    driver_change(repo)
    commit_evidence(repo, trust=_trust(floor))
    code, out = run(repo, capsys)
    expect_findings(code, out, "trust.floor.floor is not a number in (0, 0.1]")


def test_the_security_tier_keeps_the_strict_gate_for_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same unstable case that is a note on the default tier blocks on the security tier."""
    _security_tier(repo)
    driver_change(repo)
    runs = FIVE_PASSES
    commit_evidence(repo, before=runs | {"S1": "PPPPF"}, after=runs | {"S1": "PPPFP"})
    code, out = run(repo, capsys)
    expect_findings(
        code,
        out,
        "security tier needs 100% passes: S1",
        STRICT_REASON,
        absent=("note (does not block)", "trust.floor.floor"),
    )


def test_the_security_tier_needs_five_runs_for_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _security_tier(repo)
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "scored fewer than 5 after runs: S1")


def test_a_clean_security_tier_skill_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Positive control: strict scoring accepts a skill aggregate with five clean runs."""
    _security_tier(repo)
    driver_change(repo)
    runs = FIVE_PASSES
    commit_evidence(repo, before=runs, after=runs)
    code, out = run(repo, capsys)
    expect_clean(code, out)


def test_a_tier_drop_next_to_a_skill_rewrite_is_blocked(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Bundled tier removal blocks, and the gate still judges the pass on the security tier."""
    _security_tier(repo)
    write(repo, f"{CASES}/split.json", json.dumps({"splits": {"all": IDS}}))
    commit(repo, "drop the tier")
    driver_change(repo)
    runs = FIVE_PASSES
    commit_evidence(repo, before=runs | {"S1": "PPPPF"}, after=runs | {"S1": "PPPFP"})
    code, out = run(repo, capsys)
    expect_findings(
        code,
        out,
        "split.json: security tier removal requires a separate PR",
        "security tier needs 100% passes: S1",
    )


@pytest.mark.parametrize(
    ("tier", "shown"), [("Security", "'Security'"), (["security"], "['security']")]
)
def test_an_unknown_tier_blocks_a_skill(
    repo: Path, capsys: pytest.CaptureFixture[str], tier: Json, shown: str
) -> None:
    on_main(
        repo, {f"{CASES}/split.json": json.dumps({"tier": tier, "splits": {"all": IDS}})}, "tier"
    )
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, f'tier must be "security" or absent: {shown}')


def _capped_with_decision(root: Path, after: dict[str, str]) -> None:
    """Three first passes at the cap, then an owner decision for the head tree's pass."""
    driver_change(root)
    commit_evidence(root, before={"S1": "PPF"}, after=after)
    extra_pass(root, "pass-2-other", skill_tree_sha256="1" * 64)
    extra_pass(root, "pass-3-other", skill_tree_sha256="2" * 64)
    receipt = json.loads((root / EVID / "pass-1-candidate" / "receipt.json").read_text("utf-8"))
    entry = {
        "tree_key": receipt["skill_tree_sha256"],
        "date": "2026-12-12",
        "decision_id": "D19",
        "reason": "Option A: the noise-aware gate judges the head tree.",
        "pass": "pass-1-candidate",
        "aggregate_sha256": receipt["aggregate_sha256"],
    }
    write(root, f"{EVID}/owner-decision.json", json.dumps({"decisions": [entry]}))
    commit(root, "record the owner decision")


def test_an_owner_decision_at_the_cap_passes_with_the_noise_aware_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped_with_decision(repo, {"S1": "PFP"})
    code, out = run(repo, capsys)
    expect_clean(code, out)
    if UNSTABLE_NOTE not in out:
        pytest.fail(out)


def test_an_owner_decision_at_the_cap_does_not_clear_a_flip(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped_with_decision(repo, {"S1": "PFP", "S2": "PFF"})
    code, out = run(repo, capsys)
    expect_findings(code, out, "flip pass to fail: S2", absent=("the owner decides",))


def test_a_non_genuine_run_blocks_a_security_tier_skill(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Strict scoring for a skill: an aborted run is not genuine, so the pass blocks."""
    _security_tier(repo)
    driver_change(repo)
    runs = FIVE_PASSES
    commit_evidence(repo, before=runs, after=runs | {"S2": "PPPPPT"})
    code, out = run(repo, capsys)
    expect_findings(code, out, "security tier has non-genuine runs in candidate: S2")


@pytest.mark.parametrize("outcome", [1, "unknown"])
def test_a_security_tier_skill_needs_a_boolean_outcome(repo: Path, outcome: Json) -> None:
    """Strict scoring for a skill keeps the explicit scoring check of the agent tier."""
    _security_tier(repo)
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", "demo")
    agg = aggregate(FIVE_PASSES)
    case = agg["cases"][0]
    runs = case["arms"]["with"]
    graders = runs[0]["graders"]
    graders[0]["passed"] = outcome
    _, problems = stats_mod.aggregate_stats(agg, "demo", tree, strict_scoring=True)
    if not any("case S1 lacks explicit deterministic scoring evidence" in p for p in problems):
        pytest.fail(f"invalid outcome was not refused: {problems}")
    _, loose = stats_mod.aggregate_stats(agg, "demo", tree)
    if any("explicit" in p for p in loose):
        pytest.fail(f"the default tier refused it: {loose}")


def test_a_security_tier_added_at_the_head_keeps_the_strict_gate(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The tier counts at the head as well as at the merge base."""
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": IDS}}))
    commit(repo, "tier at the head")
    driver_change(repo)
    commit_evidence(repo, before={"S1": "PPF"}, after={"S1": "PFP"})
    code, out = run(repo, capsys)
    expect_findings(
        code, out, "scored fewer than 5 after runs: S1", absent=("note (does not block)",)
    )


def test_an_owner_decision_at_the_cap_does_not_clear_a_mean_drop(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped_with_decision(repo, {"S1": "PFP", "S2": "PPF", "S3": "PFP", "S4": "FPP"})
    code, out = run(repo, capsys)
    expect_findings(code, out, "above the noise floor 0.1000", absent=("the owner decides", "flip"))


ACTIVATION = '---\ntype: "regex"\nweight: 1\narm: "with-only"\n---\nloaded\n'


def _activation_tree(root: Path) -> None:
    """A security-tier split, and an activation grader declared with-only in every case."""
    files = {f"{CASES}/{c}/graders/loaded.md": ACTIVATION for c in IDS}
    files[f"{CASES}/split.json"] = json.dumps({"tier": "security", "splits": {"all": IDS}})
    on_main(root, files, "activation graders")


def _with_only(agg: dict[str, Json], name: str) -> dict[str, Json]:
    """*agg* with grader *name* reported unscored and with-only in every run.

    Returns:
        The same aggregate, changed in place.
    """
    for case in agg["cases"]:
        for one in case["arms"]["with"]:
            unscored = {"name": name, "passed": False, "weight": 1, "scored": False}
            others = [g for g in one["graders"] if g["name"] != name]
            one["graders"] = [*others, unscored | {"withOnly": True}]
    return agg


def test_an_unscored_activation_grader_passes_a_security_tier_skill(repo: Path) -> None:
    """Five passing runs and a declared with-only grader the host left unscored."""
    _activation_tree(repo)
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", "demo")
    agg = _with_only(aggregate(FIVE_PASSES), "loaded")
    stats, problems = stats_mod.aggregate_stats(agg, "demo", tree, strict_scoring=True)
    if problems or (stats["S1"].passes, stats["S1"].runs) != (5, 5):
        pytest.fail(f"a valid activation grader blocked the pass: {problems} {stats['S1']}")


def test_a_required_grader_reported_with_only_blocks_a_security_tier_skill(
    repo: Path,
) -> None:
    """The host cannot drop a grader the case does not declare with-only."""
    _activation_tree(repo)
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", "demo")
    agg = _with_only(aggregate(FIVE_PASSES), "rx")
    _, problems = stats_mod.aggregate_stats(agg, "demo", tree, strict_scoring=True)
    if not any("case S1 reports required grader(s) ['rx'] as with-only" in p for p in problems):
        pytest.fail(f"an undeclared with-only grader was not refused: {problems}")
