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
    commit,
    commit_evidence,
    driver_change,
    git,
    on_main,
    repo,
    run,
    run_gated,
    skill_md,
    write,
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
    assert "no pass directory holds a receipt.json" in out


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
    assert "gate.verdict says 'PASS' but the passes recompute to 'FAIL'" in out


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
