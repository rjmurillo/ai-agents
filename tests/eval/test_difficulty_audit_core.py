"""Tests for the difficulty audit scoring and plan rules (issue #8334)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.difficulty_audit_helpers import (
    REPO,
    core,
    host_result,
    host_run,
    make_repo,
    write_case,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


def case(name: str, gate: str = "", *, guard: bool = False):
    return core.CaseInfo("skills/alpha", name, gate, guard=guard)


def cold(name: str, verdicts: str) -> dict:
    # One letter per run in time order: P passed, F failed, E errored.
    scores = {"P": True, "F": False, "E": None}
    runs = [core.Run(f"2026-12-24T0{i}:00:00Z", scores[v]) for i, v in enumerate(verdicts)]
    return {("skills/alpha", name): runs}


def one(cases, runs):
    return core.audit({"skills/alpha": cases}, runs)[0]


def merged(*parts: dict) -> dict:
    return {key: value for part in parts for key, value in part.items()}


def test_the_first_try_is_the_earliest_run_whatever_the_order() -> None:
    runs = {
        ("skills/alpha", "S1"): [
            core.Run("2026-12-24T09:00:00Z", passed=True),
            core.Run("2026-12-24T01:00:00Z", passed=False),
        ]
    }
    row = one([case("S1")], runs)
    expect_equal((row["first_try_passes"], row["scored"], row["rate"]), (0, 1, 0.0))


def test_runs_with_one_timestamp_do_not_compare_their_verdicts() -> None:
    same = "2026-12-24T01:00:00Z"
    runs = {("skills/alpha", "S1"): [core.Run(same, passed=None), core.Run(same, passed=True)]}
    expect_equal(one([case("S1")], runs)["first_try_passes"], 1)


@pytest.mark.parametrize(("passes", "saturated"), [(8, False), (9, False), (10, True)])
def test_the_line_is_strictly_above_ninety_percent(passes: int, *, saturated: bool) -> None:
    cases = [case(f"S{i}") for i in range(10)]
    runs = merged(*(cold(f"S{i}", "P" if i < passes else "F") for i in range(10)))
    row = one(cases, runs)
    expect_equal(row["saturated"], saturated)
    expect_equal(bool(row["plan"]), saturated)


def test_an_errored_run_is_neither_a_pass_nor_a_failure() -> None:
    runs = merged(cold("S1", "P"), cold("S2", "E"))
    row = one([case("S1"), case("S2"), case("S3")], runs)
    expect_equal((row["scored"], row["errored"], row["not_run"], row["rate"]), (1, 1, 1, 1.0))


def test_a_later_run_scores_a_case_whose_first_run_errored() -> None:
    row = one([case("S1")], cold("S1", "EP"))
    expect_equal((row["errored"], row["first_try_passes"], row["rate"]), (0, 1, 1.0))


def test_a_corpus_with_no_score_has_no_rate_and_sorts_last() -> None:
    rows = core.audit(
        {
            "skills/none": [core.CaseInfo("skills/none", "S1", "", guard=False)],
            "skills/alpha": [case("S1")],
        },
        cold("S1", "F"),
    )
    expect_equal([r["corpus"] for r in rows], ["skills/alpha", "skills/none"])
    expect_equal((rows[1]["rate"], rows[1]["saturated"]), (None, False))


def actions(cases, runs) -> dict[str, str]:
    return {row["case"]: row["action"] for row in core.plan_corpus(cases, runs)}


def test_one_cold_pass_never_retires_a_case() -> None:
    cases = [case(f"S{i}") for i in range(12)]
    runs = merged(*(cold(c.case, "P") for c in cases))
    expect_equal(set(actions(cases, runs).values()), {"harden"})


def test_retirement_stops_at_the_corpus_floor() -> None:
    cases = [case(f"S{i}") for i in range(core.KEEP_CASES + 2)]
    runs = merged(*(cold(c.case, "PPP") for c in cases))
    got = list(actions(cases, runs).values())
    expect_equal(got.count("retire"), 2)
    expect_equal(got.count("harden"), core.KEEP_CASES)


def test_the_last_case_of_a_gate_is_hardened_not_retired() -> None:
    cases = [
        case("S1", "gate:a"),
        case("S2", "gate:a"),
        case("S3", "gate:b"),
        *map(case, "abcdefgh"),
    ]
    runs = merged(*(cold(c.case, "PPP") for c in cases[:3]))
    expect_equal(actions(cases, runs), {"S1": "retire", "S2": "harden", "S3": "harden"})


def test_a_repeat_failure_and_a_guard_case_are_kept() -> None:
    cases = [case("S1"), case("S2", guard=True), *map(case, "abcdefgh")]
    runs = merged(cold("S1", "PFP"), cold("S2", "PPP"))
    expect_equal(actions(cases, runs), {"S1": "keep", "S2": "keep"})


def test_a_security_tier_case_never_retires(tmp_path: Path) -> None:
    make_repo(tmp_path, skills=1)
    for index in range(core.KEEP_CASES + 1):
        write_case(tmp_path, "agents/sec", f"S{index}")
    split = tmp_path / "evals/agents/sec/split.json"
    split.write_text('{"tier": "security"}', encoding="utf-8")
    cases = core.read_cases(tmp_path)["agents/sec"]
    run = [core.Run(f"2026-12-24T0{i}:00:00Z", passed=True) for i in range(3)]
    got = actions(cases, {("agents/sec", c.case): run for c in cases})
    expect_equal(set(got.values()), {"harden"})
    split.write_text("{", encoding="utf-8")
    with pytest.raises(core.AuditError, match=r"split\.json"):
        core.read_cases(tmp_path)


def test_the_floor_is_the_floor_of_the_rewrite_evidence_gate() -> None:
    gate = (REPO / "scripts/validation/skill_rewrite_receipt.py").read_text(encoding="utf-8")
    expect(f"MIN_GATED = {core.KEEP_CASES}\n" in gate, "KEEP_CASES must equal MIN_GATED")


def test_a_case_that_failed_first_is_not_planned() -> None:
    expect_equal(actions([case("S1")], cold("S1", "FPP")), {})


def test_crossed_names_only_corpora_that_were_not_saturated_before() -> None:
    def row(name: str, *, saturated: bool) -> dict:
        return {"corpus": name, "saturated": saturated}

    now = [row("a", saturated=True), row("b", saturated=True), row("c", saturated=False)]
    expect_equal(core.crossed(now, [row("a", saturated=True), row("b", saturated=False)]), ["b"])
    expect_equal(core.crossed(now, []), ["a", "b"])


def test_read_runs_maps_the_host_dir_and_drops_unscored_runs() -> None:
    result = host_result(
        {"alpha/S1": [host_run(), host_run(error="boom"), host_run(skippedPaidGraders=True)]}
    )
    runs = core.read_runs(result, "skills")["skills/alpha", "S1"]
    expect_equal([r.passed for r in runs], [True, None, None])


@pytest.mark.parametrize(
    "result",
    [{}, {"cases": [{}]}, {"cases": [{"dir": "x", "arms": {}}]}, {"cases": None}],
)
def test_read_runs_rejects_another_shape(result: dict) -> None:
    with pytest.raises(core.AuditError, match="plugin eval shape"):
        core.read_runs(result, "skills")


def test_read_cases_skips_underscore_directories_and_reads_tags(tmp_path: Path) -> None:
    make_repo(tmp_path, skills=1)
    write_case(tmp_path, "skills/_trust", "S1")
    write_case(tmp_path, "skills/alpha", "S9", ("gate:g", "forbid-route:x"))
    corpora = core.read_cases(tmp_path)
    expect_equal(sorted(corpora), ["agents/beta", "skills/alpha"])
    expect_equal(
        corpora["skills/alpha"][1], core.CaseInfo("skills/alpha", "S9", "gate:g", guard=True)
    )


def test_a_negative_control_gate_makes_a_guard(tmp_path: Path) -> None:
    make_repo(tmp_path, skills=1)
    write_case(tmp_path, "skills/alpha", "N1", (core.NEGATIVE_GATE,))
    guards = {c.case: c.guard for c in core.read_cases(tmp_path)["skills/alpha"]}
    expect_equal(guards, {"N1": True, "S1": False})


def test_read_cases_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(core.AuditError, match="no cases under"):
        core.read_cases(tmp_path)
    make_repo(tmp_path)
    prompt = tmp_path / "evals/skills/alpha/S1/prompt.md"
    prompt.write_text("no frontmatter", encoding="utf-8")
    with pytest.raises(core.AuditError, match="cannot read case"):
        core.read_cases(tmp_path)


def test_the_committed_trees_can_be_read() -> None:
    corpora = core.read_cases(REPO)
    expect({n.split("/")[0] for n in corpora} == {"skills", "agents"}, "both trees hold cases")
