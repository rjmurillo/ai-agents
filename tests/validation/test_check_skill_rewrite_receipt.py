"""End to end: the gate reads a schema-2 receipt and recomputes it from the tree."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.validation.skill_rewrite_helpers import (
    CASES,
    EVID,
    MOVED,
    REF,
    SKILL,
    aggregate,
    commit,
    commit_evidence,
    driver_change,
    git,
    on_main,
    pass_receipt,
    repo,
    run,
    run_gated,
    skill_md,
    skills_mod,
    write,
    write_pass,
)

__all__ = ["repo"]


def test_passing_receipt_clears_the_gate(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = run_gated(repo, capsys)
    assert code == 0, out
    assert "1 gated" in out


def test_gated_change_without_a_receipt_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run_gated(repo, capsys, evidence=False)
    assert code == 1
    assert "no pass directory added by this change holds a receipt.json" in out


def test_ungated_change_needs_no_receipt(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, REF, "Reworded reference.\n")
    commit(repo, "doc")
    code, out = run(repo, capsys)
    assert code == 0 and "0 gated" in out


def test_missing_claude_version_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo, claude_version="")
    code, out = run(repo, capsys)
    assert code == 1 and "receipt claude_version must be a nonempty string" in out


def test_schema_one_receipt_is_refused(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo, schema=1)
    code, out = run(repo, capsys)
    assert code == 1 and "receipt schema must be 2" in out


_HASH_FINDING = {
    "prompt_surface_sha256": "prompt_surface_sha256 does not match the head surface",
    "skill_tree_sha256": "no whole-corpus candidate pass holds the head skill tree",
    "cases_sha256": "cases_sha256 does not match the case tree at HEAD",
    "split_fingerprint": "split_fingerprint does not match the case tree at HEAD",
}


@pytest.mark.parametrize("key", sorted(_HASH_FINDING))
def test_a_hash_that_the_tree_does_not_recompute_fails(
    repo: Path, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    driver_change(repo)
    over: dict[str, Any] = {key: "0" * 64}
    commit_evidence(repo, **over)
    code, out = run(repo, capsys)
    assert code == 1 and _HASH_FINDING[key] in out


def test_a_script_edit_changes_the_skill_tree_hash(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    write(repo, "src/claude/skills/demo/scripts/helper.py", "x = 1\n")
    commit(repo, "script")
    code, out = run(repo, capsys)
    assert code == 1 and _HASH_FINDING["skill_tree_sha256"] in out


def test_aggregate_hash_mismatch_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo, aggregate_sha256="1" * 64)
    code, out = run(repo, capsys)
    assert code == 1 and "aggregate_sha256 does not match" in out


def test_fewer_than_eight_gated_cases_fails_the_floor(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "main")
    for i in (7, 8):
        git(repo, "rm", "-rq", f"{CASES}/S{i}")
    commit(repo, "fewer cases")
    git(repo, "checkout", "-q", "-B", "feature")
    driver_change(repo)
    commit_evidence(repo, n=6)
    code, out = run(repo, capsys, base="main")
    assert code == 1 and "gated-case floor: 6 gated cases" in out


def test_advisory_only_cases_do_not_count_toward_the_floor(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for i in (6, 7, 8):
        write(repo, f"{CASES}/S{i}/graders/rx.md", '---\ntype: "llm"\nweight: 1\n---\nok\n')
    commit(repo, "advisory")
    on_main_files = {
        f"{CASES}/S{i}/graders/rx.md": '---\ntype: "llm"\nweight: 1\n---\nok\n' for i in (6, 7, 8)
    }
    git(repo, "checkout", "-q", "main")
    for rel, text in on_main_files.items():
        write(repo, rel, text)
    commit(repo, "advisory on main")
    git(repo, "checkout", "-q", "-B", "feature")
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    assert code == 1 and "gated-case floor: 5 gated cases" in out


def test_carried_floor_needs_six_clean_baseline_cases(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    flaky = {f"S{i}": "PFP" for i in range(1, 4)}
    commit_evidence(repo, before=flaky, after=flaky)
    code, out = run(repo, capsys)
    assert code == 1 and "carried floor: 5 gated cases" in out


def test_a_pass_to_fail_flip_blocks(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "FFF"}, gate={"verdict": "PASS"})
    code, out = run(repo, capsys)
    assert code == 1 and "flip pass to fail: S1" in out


def test_forty_percent_flake_blocks(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "PPFFF"})
    code, out = run(repo, capsys)
    assert code == 1 and "flake above 40%: S1" in out


def test_unscored_expected_grader_is_not_a_pass(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "PUU"})
    code, out = run(repo, capsys)
    assert code == 1 and "scored fewer than 3 after runs: S1" in out


def test_edited_case_without_a_retired_row_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, f"{CASES}/S1/prompt.md", '---\nname: "demo.S1"\n---\nReworded task.\n')
    commit(repo, "edit case")
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    assert code == 1 and "S1" in out and "retired.json does not exist" in out


def test_edited_case_with_a_retired_row_and_test_passes_that_rule(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, f"{CASES}/S1/prompt.md", '---\nname: "demo.S1"\n---\nReworded task.\n')
    row = {
        "retired": [
            {"scenario": "S1", "test": "tests/skills/demo/test_demo.py::TestX::test_replaces"}
        ]
    }
    write(repo, f"{EVID}/retired.json", json.dumps(row))
    commit(repo, "edit case")
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    assert "retired.json" not in out and "replacing test" not in out
    assert code == 0, out


def test_case_edit_in_the_same_commit_as_the_skill_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, SKILL, skill_md("driver", body="\n".join(MOVED)))
    write(repo, f"{CASES}/S1/prompt.md", '---\nname: "demo.S1"\n---\nOther task.\n')
    commit(repo, "both")
    commit_evidence(repo)
    code, out = run(repo, capsys)
    assert code == 1 and "changes in the same commit as the skill" in out


def test_editing_a_stored_aggregate_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo)
    path = repo / EVID / "pass-1-candidate" / "aggregate-result.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    commit(repo, "edit aggregate")
    code, out = run(repo, capsys)
    assert code == 1 and "aggregates are append-only" in out


def test_base_commit_must_be_an_ancestor_of_the_base_ref(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, base_commit=git(repo, "rev-parse", "HEAD"))
    code, out = run(repo, capsys)
    assert code == 1 and "is not an ancestor of" in out


def test_edit_to_the_gate_module_in_a_gated_change_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "scripts/validation/skill_rewrite_receipt.py", "x = 1\n")
    commit(repo, "touch judge")
    code, out = run_gated(repo, capsys)
    assert code == 1 and "may not also change" in out


def test_main_may_carry_new_cases_before_the_branch(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    on_main(repo, {f"{CASES}/S9/prompt.md": '---\nname: "demo.S9"\n---\nTask 9.\n'}, "extra case")
    code, out = run_gated(repo, capsys)
    assert code == 1
    assert "S9" in out  # the aggregate has 8 cases; the tree now has 9


def _extra_pass(
    root: Path,
    name: str,
    after: dict[str, str] | None = None,
    kind: str = "candidate",
    agg_over: dict[str, Any] | None = None,
    **over: Any,
) -> None:
    git_ = skills_mod.Git(root)
    agg = aggregate(after, 8, **(agg_over or {}))
    write_pass(root, name, agg, pass_receipt(root, git_, "HEAD", agg, kind, **over))
    commit(root, f"add {name}")


def test_a_failed_first_whole_corpus_pass_cannot_be_replaced_by_a_later_pass(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "FFF"})
    _extra_pass(repo, "pass-2-candidate")
    code, out = run(repo, capsys)
    assert code == 1 and "flip pass to fail: S1" in out


def test_a_partial_first_pass_does_not_decide(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    git_ = skills_mod.Git(repo)
    base = aggregate()
    partial = aggregate({"S1": "FFF"}, skilloptPartial=True)
    write_pass(repo, "pass-0-baseline", base, pass_receipt(repo, git_, "main", base, "baseline"))
    write_pass(
        repo, "pass-1-partial", partial, pass_receipt(repo, git_, "HEAD", partial, "candidate")
    )
    commit(repo, "baseline and a partial pass")
    _extra_pass(repo, "pass-2-candidate")
    code, out = run(repo, capsys)
    assert code == 0, out


def test_three_trees_with_first_passes_hand_the_decision_to_the_owner(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _extra_pass(repo, "pass-2-other", skill_tree_sha256="1" * 64)
    _extra_pass(repo, "pass-3-other", skill_tree_sha256="2" * 64)
    code, out = run(repo, capsys)
    assert code == 1 and "the owner decides" in out


def test_editing_a_receipt_after_it_was_committed_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, after={"S1": "FFF"})
    path = repo / EVID / "pass-1-candidate" / "receipt.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["pass_kind"] = "trust"
    path.write_text(json.dumps(doc), encoding="utf-8")
    commit(repo, "reclassify the failed pass")
    code, out = run(repo, capsys)
    assert code == 1 and "receipt.json" in out and "append-only" in out


def test_a_deleted_receipt_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _extra_pass(repo, "pass-2-candidate")
    git(repo, "rm", "-q", f"{EVID}/pass-1-candidate/receipt.json")
    commit(repo, "drop a receipt")
    code, out = run(repo, capsys)
    assert code == 1 and "has no receipt.json beside it" in out


@pytest.mark.parametrize("flag", ["skilloptPartial", "partial"])
def test_a_partial_deciding_pass_forms_no_verdict(
    repo: Path, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    driver_change(repo)
    git_ = skills_mod.Git(repo)
    base = aggregate()
    cand = aggregate()
    cand[flag] = True
    write_pass(repo, "pass-0-baseline", base, pass_receipt(repo, git_, "main", base, "baseline"))
    write_pass(repo, "pass-1-candidate", cand, pass_receipt(repo, git_, "HEAD", cand, "candidate"))
    commit(repo, "partial")
    code, out = run(repo, capsys)
    assert code == 1 and "no whole-corpus candidate pass holds the head skill tree" in out


def _history_on_main(root: Path, passes: list[tuple[str, str, dict[str, Any]]]) -> None:
    """Commit already-merged pass directories on main, then rebuild the feature branch."""
    git(root, "checkout", "-q", "main")
    git_ = skills_mod.Git(root)
    for name, kind, over in passes:
        agg = aggregate(None, 8)
        write_pass(root, name, agg, pass_receipt(root, git_, "HEAD", agg, kind, **over))
    commit(root, "merged evidence")
    git(root, "checkout", "-q", "-B", "feature")


def test_a_merged_receipt_is_not_reverified_against_a_grown_corpus(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _history_on_main(
        repo, [("old-0-baseline", "baseline", {}), ("old-1-candidate", "candidate", {})]
    )
    write(repo, f"{CASES}/S9/prompt.md", '---\nname: "demo.S9"\n---\nTask 9.\n')
    write(repo, f"{CASES}/S9/graders/rx.md", '---\ntype: "regex"\nweight: 1\n---\nok\n')
    write(repo, f"{CASES}/S9/graders/judge.md", '---\ntype: "llm"\nweight: 1\n---\nGood.\n')
    commit(repo, "grow the corpus")
    driver_change(repo)
    commit_evidence(repo, n=9)
    code, out = run(repo, capsys)
    assert code == 0, out


def test_a_new_receipt_is_still_verified_against_the_corpus(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo, cases_sha256="0" * 64)
    code, out = run(repo, capsys)
    assert code == 1 and "cases_sha256 does not match the case tree at HEAD" in out


def test_merged_first_passes_do_not_count_toward_the_attempt_limit(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _history_on_main(
        repo,
        [
            (f"old-{i}-candidate", "candidate", {"skill_tree_sha256": str(i) * 64})
            for i in (1, 2, 3)
        ],
    )
    driver_change(repo)
    commit_evidence(repo)
    code, out = run(repo, capsys)
    assert code == 0, out


def test_a_merged_pass_cannot_stand_in_for_this_changes_evidence(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _history_on_main(
        repo, [("old-0-baseline", "baseline", {}), ("old-1-candidate", "candidate", {})]
    )
    code, out = run_gated(repo, capsys, evidence=False)
    assert code == 1 and "added by this change" in out


def test_the_earlier_started_pass_decides_even_when_its_name_sorts_later(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _extra_pass(
        repo,
        "pass-2-ran-first",
        {"S1": "FFF"},
        agg_over={"startedAt": "2026-11-28T09:00:00.000Z"},
    )
    code, out = run(repo, capsys)
    assert code == 1 and "flip pass to fail: S1" in out


def test_the_later_started_pass_is_diagnostic_only(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _extra_pass(
        repo, "pass-0-ran-last", {"S1": "FFF"}, agg_over={"startedAt": "2026-11-28T23:00:00.000Z"}
    )
    code, out = run(repo, capsys)
    assert code == 0, out


def test_equal_started_at_between_candidates_of_one_tree_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    stamp = {"startedAt": "2026-11-28T11:00:00.000Z"}
    git_ = skills_mod.Git(repo)
    base = aggregate()
    write_pass(repo, "pass-0-baseline", base, pass_receipt(repo, git_, "main", base, "baseline"))
    for name in ("pass-1-candidate", "pass-2-candidate"):
        agg = aggregate(None, 8, **stamp)
        write_pass(repo, name, agg, pass_receipt(repo, git_, "HEAD", agg, "candidate"))
    commit(repo, "two candidates, one clock reading")
    code, out = run(repo, capsys)
    assert code == 1 and "share an equal startedAt" in out


def test_missing_started_at_between_candidates_of_one_tree_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    commit_evidence(repo)
    _extra_pass(repo, "pass-2-candidate", agg_over={"startedAt": None})
    code, out = run(repo, capsys)
    assert code == 1 and "pass pass-2-candidate: aggregate has no readable startedAt" in out


def test_a_lone_candidate_needs_no_started_at(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver_change(repo)
    git_ = skills_mod.Git(repo)
    base, cand = aggregate(startedAt=None), aggregate(startedAt=None)
    write_pass(repo, "pass-0-baseline", base, pass_receipt(repo, git_, "main", base, "baseline"))
    write_pass(repo, "pass-1-candidate", cand, pass_receipt(repo, git_, "HEAD", cand, "candidate"))
    commit(repo, "no clock, one candidate")
    code, out = run(repo, capsys)
    assert code == 0, out
