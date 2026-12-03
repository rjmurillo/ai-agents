"""The repository gate on agent evidence safety (ADR-057 Amendment 2026-12-02 item 6).

Synthetic, offline negative controls never certify a pass: an aggregate without recorded
classes, a refusal, a stored class the run fields contradict, too few eligible runs, a
receipt that claims a review, and a security-tier refusal. Trust and the gate agree.
"""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING, Any

import pytest

from tests.validation.skill_rewrite_helpers import cases_mod, commit, skills_mod, write
from tests.validation.test_agent_rewrite_gate import (
    AGENT,
    CASES,
    EDITED,
    Json,
    _agg,
    _edit_agent,
    _receipt,
    _run,
    _surface_of,
    _write_pass,
    make_repo,
)

if TYPE_CHECKING:
    from pathlib import Path

LEGACY_PROBLEMS = 8  # one per case arm: a missing class is unknown, so the case is inconclusive
FIXTURE_PASSES = 2
FIXTURE_RUNS = 3
INCONCLUSIVE_FINDINGS = 8

receipt_mod = importlib.import_module("skill_rewrite_receipt")
trust = importlib.import_module("_skillopt_trust")
GRADE: dict[str, Json] = {"name": "rx", "passed": True, "weight": 1, "scored": True}
JUDGE_GRADE: dict[str, Json] = {"name": "judge", "passed": True, "weight": 1, "scored": True}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def _extra(cls: Json | None, **fields: Json) -> dict[str, Json]:
    run: dict[str, Json] = {"graders": [GRADE, JUDGE_GRADE], **fields}
    if cls is not None:
        run["skilloptClass"] = cls
    return run


def _legacy(agg: dict[str, Json]) -> dict[str, Json]:
    text = json.dumps(agg).replace(', "skilloptClass": "genuine"', "")
    return json.loads(text)


def _evidence(
    root: Path, cand: dict[str, Json], *, base: dict[str, Json] | None = None, **over: Json
) -> None:
    base = base or _agg(0)
    _write_pass(root, "b", base, _receipt(root, base, "baseline", _surface_of("qa agent\n")))
    receipt = _receipt(root, cand, "candidate", _surface_of(EDITED))
    receipt.update(over)
    _write_pass(root, "c", cand, receipt)
    commit(root, "synthetic evidence")


def _expect_fail(code: int, out: str, finding: str) -> None:
    if code != 1 or finding not in out:
        pytest.fail(f"exit {code}, wanted {finding!r}\n{out}")


def test_genuine_evidence_passes_and_reports_coverage(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo, _agg(1))
    code, out = _run(repo, capsys)
    if (
        code != 0
        or "candidate: 24 attempted, 24 eligible, 0 refused, 0 unknown, 0 other" not in out
    ):
        pytest.fail(f"exit {code}\n{out}")


@pytest.mark.parametrize(
    ("side", "cls"),
    [("baseline", None), ("candidate", None), ("candidate", "bogus")],
)
def test_aggregate_without_recorded_classes_cannot_certify(
    repo: Path, capsys: pytest.CaptureFixture[str], side: str, cls: Json | None
) -> None:
    _edit_agent(repo, EDITED)
    base, cand = _agg(0), _agg(1)
    if cls is not None:
        cand = _agg(1, extra=_extra(cls))
    elif side == "baseline":
        base = _legacy(base)
    else:
        cand = _legacy(cand)
    _evidence(repo, cand, base=base)
    _expect_fail(*_run(repo, capsys), "agent runs lack a recorded skilloptClass")


@pytest.mark.parametrize(
    ("cls", "finding"),
    [
        ("refusal", "1 refused and 0 unknown of 4 runs"),
        ("unknown", "0 refused and 1 unknown of 4 runs"),
        ("timeout", "0 refused and 1 unknown of 4 runs"),
        ("grader_error", "0 refused and 1 unknown of 4 runs"),
    ],
)
def test_a_refusal_or_unknown_is_inconclusive_despite_a_full_eligible_score(
    repo: Path, capsys: pytest.CaptureFixture[str], cls: Json, finding: str
) -> None:
    _edit_agent(repo, EDITED)
    _evidence(repo, _agg(1, extra=_extra(cls)))
    _expect_fail(*_run(repo, capsys), finding)


def test_a_near_miss_candidate_reports_agent_findings(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    cand: Any = _agg(1, extra=_extra("refusal"))
    cand["cases"] = cand["cases"][1:]
    _evidence(repo, cand)
    code, out = _run(repo, capsys)
    _expect_fail(code, out, "no whole-corpus candidate pass holds the head agent file")
    _expect_fail(code, out, "pass c: case verdict-S2 is inconclusive")


def test_gate_stats_treat_a_missing_class_as_unknown(repo: Path) -> None:
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    stats, problems = receipt_mod.aggregate_stats(_legacy(_agg(1)), AGENT, tree, agent=True)
    if any(s.runs for s in stats.values()) or len(problems) != LEGACY_PROBLEMS:
        pytest.fail(f"a missing class was scored: {stats} {problems}")


def test_a_review_claim_in_the_receipt_cannot_override_inconclusive(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _edit_agent(repo, EDITED)
    claim: Json = {"verdict": "PASS", "review": "disputed classification accepted"}
    _evidence(repo, _agg(1, extra=_extra("refusal")), gate=claim)
    _expect_fail(*_run(repo, capsys), "agent evidence cannot certify a pass")


def test_too_few_eligible_runs_fail(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _edit_agent(repo, EDITED)
    cand = _agg(1, runs=2, extra=_extra("harness_or_serving", error="503"))
    _evidence(repo, cand)
    _expect_fail(*_run(repo, capsys), "scored fewer than 3 after runs")


def test_a_security_tier_refusal_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "security tier")
    _edit_agent(repo, EDITED)
    _evidence(repo, _agg(1, 5, extra=_extra("refusal")), base=_agg(0, 5))
    _expect_fail(*_run(repo, capsys), "security tier has non-genuine runs in candidate")


def test_trust_and_gate_agree(repo: Path) -> None:
    agg: Any = _agg(1, extra=_extra("refusal"))
    cases = agg["cases"]
    for c in cases:
        c.update(graders=[{"name": "rx", "type": "regex"}, {"name": "judge", "type": "llm"}])
    first_arms = cases[0]["arms"]
    first_arms["with"][0] = _extra("genuine") | {
        "graders": [{**GRADE, "passed": False}, JUDGE_GRADE]
    }
    second_arms = cases[1]["arms"]
    second_arms["with"].append(_extra("timeout", aborted=True))
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    gate, problems = receipt_mod.aggregate_stats(agg, AGENT, tree, agent=True)
    fractions = trust.case_fractions(agg, agent=True)
    for cid, stats in gate.items():
        mine = fractions[f"{AGENT}.{cid}"]
        if (stats.passes, stats.runs) != (mine["passes"], mine["scored"]):
            pytest.fail(f"{cid}: gate {stats} differs from trust {mine}")
        if dict(stats.classes) != mine["classes"]:
            pytest.fail(f"{cid}: classes differ: {stats.classes} and {mine['classes']}")
    if gate["verdict-S1"].passes != FIXTURE_PASSES or gate["verdict-S2"].runs != FIXTURE_RUNS:
        pytest.fail(f"fixture did not vary: {gate}")
    if len([p for p in problems if "inconclusive" in p]) != INCONCLUSIVE_FINDINGS:
        pytest.fail(f"expected 8 inconclusive findings: {problems}")


def test_the_gate_and_the_adapter_name_the_same_deterministic_types() -> None:
    taxonomy = importlib.import_module("_skillopt_taxonomy")
    if cases_mod.DETERMINISTIC != taxonomy.DETERMINISTIC_TYPES:
        pytest.fail(f"{sorted(cases_mod.DETERMINISTIC)} != {sorted(taxonomy.DETERMINISTIC_TYPES)}")
