"""The owner decision record clears the ADR-127 decision 9 cap for exactly one tree."""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

import pytest

from scripts.validation.skill_rewrite_owner_decision import (
    _PR_COMPLETE_ROUTING_DECISION,
    FIRST_PASS_CAP,
    decision_findings,
)
from tests.validation.skill_rewrite_helpers import (
    EVID,
    MOVED,
    SKILL,
    aggregate,
    commit,
    commit_evidence,
    driver_change,
    expect_clean,
    expect_findings,
    extra_pass,
    git,
    on_main,
    pass_receipt,
    repo,
    run,
    skill_md,
    skills_mod,
    write,
    write_pass,
)

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["repo"]


def _entry(
    root: Path, directory: str = "pass-1-candidate", approves: str = "", **over: str | int
) -> dict[str, str | int]:
    receipt = json.loads((root / EVID / directory / "receipt.json").read_text("utf-8"))
    return {
        "tree_key": receipt["skill_tree_sha256"],
        "date": "2026-12-11",
        "decision_id": "D6",
        "reason": "Approve the round 4 tree.",
        "pass": approves or directory,
        "aggregate_sha256": receipt["aggregate_sha256"],
        **over,
    }


def _decide(root: Path, *entries: dict[str, str | int]) -> None:
    """Commit an owner-decision record, by default one that approves the head tree's pass."""
    write(root, f"{EVID}/owner-decision.json", json.dumps({"decisions": entries or [_entry(root)]}))
    commit(root, "record the owner decision")


def _old_entry() -> dict[str, str | int]:
    return {
        "tree_key": "4" * 64,
        "date": "2026-11-01",
        "decision_id": "D1",
        "reason": "An earlier approval.",
        "pass": "old-1-candidate",
        "aggregate_sha256": "5" * 64,
    }


def _capped(root: Path) -> None:
    driver_change(root)
    commit_evidence(root)
    extra_pass(root, "pass-2-other", skill_tree_sha256="1" * 64)
    extra_pass(root, "pass-3-other", skill_tree_sha256="2" * 64)


def test_an_owner_decision_for_the_head_tree_clears_the_cap(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo)
    code, out = run(repo, capsys)
    expect_clean(code, out)


def test_an_owner_decision_still_meets_the_floor_and_baseline_checks(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "FFF"})
    extra_pass(repo, "pass-2-other", skill_tree_sha256="1" * 64)
    extra_pass(repo, "pass-3-other", skill_tree_sha256="2" * 64)
    _decide(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "flip pass to fail: S1", absent=("the owner decides",))


def test_an_owner_decision_for_another_tree_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo, _entry(repo, tree_key="3" * 64))
    code, out = run(repo, capsys)
    expect_findings(code, out, "not the head tree", "the owner decides")


def test_an_owner_decision_for_other_evidence_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo, _entry(repo, aggregate_sha256="6" * 64))
    code, out = run(repo, capsys)
    expect_findings(code, out, "approves aggregate", "the owner decides")


def test_an_owner_decision_naming_another_pass_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo, _entry(repo, approves="pass-2-other"))
    code, out = run(repo, capsys)
    expect_findings(code, out, "first whole-corpus pass is 'pass-1-candidate'")


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        '{"decisions": {}}',
        '{"decisions": [1]}',
        '{"decisions": [], "extra": 1}',
        '{"decisions": [{"tree_key": "x"}]}',
    ],
)
def test_a_malformed_owner_decision_fails_closed(
    repo: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    _capped(repo)
    write(repo, f"{EVID}/owner-decision.json", text)
    commit(repo, "malformed record")
    code, out = run(repo, capsys)
    expect_findings(code, out, "owner-decision.json", "the owner decides")


@pytest.mark.parametrize(
    "over",
    [
        {"date": "2026-13-40"},
        {"date": "12/11/2026"},
        {"reason": " "},
        {"decision_id": 6},
        {"decision_id": "D6\nFAIL forged"},
        {"reason": "one\ntwo"},
        {"reason": "x" * 501},
        {"tree_key": "A" * 64},
        {"unknown": "field"},
    ],
)
def test_an_owner_decision_with_a_bad_field_fails(
    repo: Path, capsys: pytest.CaptureFixture[str], over: dict[str, str | int]
) -> None:
    _capped(repo)
    _decide(repo, {**_entry(repo), **over})
    code, out = run(repo, capsys)
    expect_findings(code, out, "owner-decision.json")


def test_a_fourth_tree_cannot_reuse_the_approval(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    extra_pass(repo, "pass-4-other", skill_tree_sha256="3" * 64)
    _decide(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "a decision covers exactly 3", "the owner decides")


@pytest.mark.parametrize(
    "changed",
    [
        "",
        "skill",
        "fifth_tree",
        "duplicate_decision",
        "tree_key",
        "date",
        "decision_id",
        "reason",
        "pass_name",
        "aggregate_sha256",
        "head_tree",
        "deciding_pass",
        "deciding_aggregate",
    ],
)
def test_four_tree_exception_requires_the_exact_approved_pr_evidence(changed: str) -> None:
    approved = _PR_COMPLETE_ROUTING_DECISION
    entry = approved._replace(**{changed: "different"}) if changed in approved._fields else approved
    entries = [entry, approved] if changed == "duplicate_decision" else [entry]
    result = decision_findings(
        entries,
        skill="other" if changed == "skill" else "pr",
        first_passes=5 if changed == "fifth_tree" else 4,
        tree_key="other" if changed == "head_tree" else approved.tree_key,
        deciding_pass="other" if changed == "deciding_pass" else approved.pass_name,
        deciding_aggregate="other"
        if changed == "deciding_aggregate"
        else approved.aggregate_sha256,
    )
    assert result.approved == (not changed)
    assert bool(result.findings) == bool(changed)


def test_two_decisions_for_the_head_tree_fail(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo, _entry(repo), _entry(repo, decision_id="D7"))
    code, out = run(repo, capsys)
    expect_findings(code, out, "holds 2 decisions for the head tree")


def test_a_decision_without_a_whole_corpus_head_pass_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    git_ = skills_mod.Git(repo)
    base, partial = aggregate(), aggregate({"S1": "FFF"}, skilloptPartial=True)
    write_pass(repo, "pass-0-baseline", base, pass_receipt(repo, git_, "main", base, "baseline"))
    write_pass(
        repo, "pass-1-partial", partial, pass_receipt(repo, git_, "HEAD", partial, "candidate")
    )
    commit(repo, "baseline and a partial pass")
    extra_pass(repo, "pass-2-other", skill_tree_sha256="1" * 64)
    extra_pass(repo, "pass-3-other", skill_tree_sha256="2" * 64)
    extra_pass(repo, "pass-4-other", skill_tree_sha256="3" * 64)
    _decide(repo, _entry(repo, "pass-1-partial"))
    code, out = run(repo, capsys)
    expect_findings(code, out, "first whole-corpus pass is None")


def test_a_duplicate_key_in_the_record_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    entry = json.dumps(_entry(repo))
    text = '{"decisions": [' + entry[:-1] + ', "reason": "other"}]}'
    write(repo, f"{EVID}/owner-decision.json", text)
    commit(repo, "duplicate key")
    code, out = run(repo, capsys)
    expect_findings(code, out, "repeats a key", "the owner decides")


def test_a_changed_merge_base_decision_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = {**_old_entry(), "reason": "Original."}
    on_main(repo, {f"{EVID}/owner-decision.json": json.dumps({"decisions": [old]})}, "merged")
    _capped(repo)
    _decide(repo, {**old, "reason": "Rewritten."}, _entry(repo))
    code, out = run(repo, capsys)
    expect_findings(code, out, "an entry at the merge base changed")


def test_a_malformed_merge_base_record_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    on_main(repo, {f"{EVID}/owner-decision.json": "not json"}, "merged")
    _capped(repo)
    _decide(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "is not readable JSON")


def test_an_appended_decision_is_judged_beside_a_merged_one(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _old_entry()
    on_main(repo, {f"{EVID}/owner-decision.json": json.dumps({"decisions": [old]})}, "merged")
    _capped(repo)
    _decide(repo, old, _entry(repo))
    code, out = run(repo, capsys)
    expect_clean(code, out)


def test_an_owner_decision_without_the_cap_is_a_finding(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _decide(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "there is no cap to decide")


def test_three_trees_without_an_owner_decision_still_fail(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    code, out = run(repo, capsys)
    expect_findings(code, out, "the owner decides")


def test_an_owner_decision_record_cannot_be_deleted(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capped(repo)
    _decide(repo)
    on_main(
        repo,
        {f"{EVID}/owner-decision.json": (repo / EVID / "owner-decision.json").read_text("utf-8")},
        "merged",
    )
    (repo / EVID / "owner-decision.json").unlink()
    commit(repo, "drop the record")
    code, out = run(repo, capsys)
    expect_findings(code, out, "append-only")


def test_a_merged_owner_decision_is_history_and_is_not_judged_again(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _decide(repo)
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge", "feature")
    git(repo, "checkout", "-q", "-B", "next")
    write(repo, SKILL, skill_md("driver", body="\n".join(MOVED) + "\nmore"))
    commit(repo, "edit the skill again")
    git_ = skills_mod.Git(repo)
    for name, ref, kind in (
        ("next-0-baseline", "main", "baseline"),
        ("next-1-candidate", "HEAD", "candidate"),
    ):
        agg = aggregate(None, 8)
        write_pass(repo, name, agg, pass_receipt(repo, git_, ref, agg, kind))
    commit(repo, "fresh evidence")
    code, out = run(repo, capsys)
    expect_clean(code, out)


def test_the_cap_matches_the_adapter_cap() -> None:
    adapter = importlib.import_module("_skillopt_evidence_receipt")
    if FIRST_PASS_CAP != adapter.MAX_FIRST_PASSES:
        pytest.fail(f"{FIRST_PASS_CAP} != {adapter.MAX_FIRST_PASSES}")
