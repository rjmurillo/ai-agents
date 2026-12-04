"""The agent gate holds when the case tree or the agent file goes away (ADR-057 amendment item 4).

An agent is skipped for want of a case tree only when no tree is present at HEAD, at the merge
base, or at the base ref, for the agent or for a deleted agent it may replace. These tests reuse
the throwaway repository of ``test_agent_rewrite_gate.py``.
"""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import (
    cases_mod,
    checker,
    commit,
    git,
    skills_mod,
    write,
)
from tests.validation.test_agent_rewrite_gate import (
    AGENT,
    AGENT_FILE,
    CASES,
    EDITED,
    EVID,
    ROOT,
    Json,
    _agg,
    _edit_agent,
    _receipt,
    _run,
    _surface_of,
    _write_pass,
)
from tests.validation.test_agent_rewrite_gate import repo as agent_repo

if TYPE_CHECKING:
    from pathlib import Path

repo = agent_repo


def test_deleting_the_case_tree_and_editing_the_agent_is_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "rm", "-rq", CASES)
    write(repo, AGENT_FILE, EDITED)
    commit(repo, "drop the cases and edit the agent")
    code, out = _run(repo, capsys)
    if code != 1 or f"agent {AGENT} is gated" not in out:
        pytest.fail(f"exit {code}\n{out}")
    if f"{AGENT}: " not in out or "holds no cases" not in out:
        pytest.fail(f"no named finding\n{out}")


def test_renaming_the_agent_file_with_a_rewrite_is_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "mv", AGENT_FILE, "src/claude/agents/qa2.md")
    write(repo, "src/claude/agents/qa2.md", EDITED)
    commit(repo, "rename the agent")
    code, out = _run(repo, capsys)
    if code != 1 or "a new agent lands beside a deleted one, so it may be a rename" not in out:
        pytest.fail(f"exit {code}\n{out}")
    if "agent qa2 is not gated" in out:
        pytest.fail(f"qa2 skipped\n{out}")


def test_a_new_agent_with_no_tree_at_either_ref_and_no_deletion_is_not_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "src/claude/agents/fresh.md", "fresh agent\n")
    commit(repo, "add an agent")
    code, out = _run(repo, capsys)
    if code != 0 or "agent fresh is not gated: evals/agents/fresh/ holds no case tree" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_new_agent_with_a_case_tree_and_no_deletion_is_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "src/claude/agents/fresh.md", "fresh agent\n")
    write(repo, "evals/agents/fresh/verdict-S1/prompt.md", "---\nname: fresh.verdict-S1\n---\nT.\n")
    commit(repo, "add an agent with cases")
    code, out = _run(repo, capsys)
    if code != 1 or "agent fresh is gated:" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_new_agent_beside_a_deleted_agent_with_no_cases_is_not_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "rm", "-q", "src/claude/agents/critic.md")
    write(repo, "src/claude/agents/fresh.md", "fresh agent\n")
    commit(repo, "replace an agent that has no cases")
    code, out = _run(repo, capsys)
    if code != 0 or "agent fresh is not gated: evals/agents/fresh/ holds no case tree" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_agent_retirement_keeps_prior_evidence(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = f"{EVID}/old/receipt.json"
    git(repo, "checkout", "-q", "main")
    write(repo, path, "{}")
    commit(repo, "historical fixture")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "--ff-only", "main")
    git(repo, "rm", "-q", AGENT_FILE, path)
    commit(repo, "retire agent and remove receipt")
    code, out = _run(repo, capsys)
    if code != 1 or "aggregates are append-only" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_agent_history_checks_each_committed_receipt(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = f"{EVID}/old/receipt.json"
    write(repo, path, "{}")
    commit(repo, "historical fixture")
    git(repo, "rm", "-q", path)
    commit(repo, "remove fixture")
    code, out = _run(repo, capsys)
    if code != 1 or "aggregates are append-only" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_ordinary_agent_counts_only_explicit_declared_scores(repo: Path) -> None:
    receipt = importlib.import_module("skill_rewrite_receipt")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    extra: Json = {"graders": [{"name": "rx", "passed": True, "weight": 1, "withOnly": True}]}
    stats, problems = receipt.aggregate_stats(_agg(runs=2, extra=extra), AGENT, tree, agent=True)
    for case in stats.values():
        if (case.runs, case.passes, dict(case.classes).get("grader_error")) != (2, 2, 1):
            pytest.fail(f"ordinary agent score counts are wrong: {case}")
    if problems or set(stats) != set(tree.gated):
        pytest.fail(f"unexpected aggregate findings: {problems}")


@pytest.mark.parametrize("stamp", [None, 0, 1])
def test_agent_baseline_has_to_precede_candidate(
    repo: Path, capsys: pytest.CaptureFixture[str], stamp: int | None
) -> None:
    _edit_agent(repo, EDITED)
    base, cand = _agg(1), _agg(stamp or 0)
    if stamp is None:
        cand.pop("startedAt")
    _write_pass(repo, "b", base, _receipt(repo, base, "baseline", _surface_of("qa agent\n")))
    _write_pass(repo, "c", cand, _receipt(repo, cand, "candidate", _surface_of(EDITED)))
    commit(repo, "fixture passes")
    code, out = _run(repo, capsys)
    if code != 1 or "agent baseline must start before its deciding candidate" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_existing_agent_can_gain_a_case_tree(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "main")
    write(repo, "src/claude/agents/fresh.md", "fresh agent\n")
    commit(repo, "add agent without cases")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "--ff-only", "main")
    write(repo, "evals/agents/fresh/verdict-S1/prompt.md", "---\nname: fresh.verdict-S1\n---\nT.\n")
    commit(repo, "add initial case tree")
    code, out = _run(repo, capsys)
    if code != 0 or "agent fresh is not gated" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_a_branch_forked_before_the_case_tree_landed_is_gated(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "rm", "-rq", CASES)
    commit(repo, "a fork point with no cases")
    git(repo, "branch", "target")
    write(repo, AGENT_FILE, EDITED)
    commit(repo, "edit the agent on a stale branch")
    git(repo, "checkout", "-q", "target")
    git(repo, "checkout", "main", "--", CASES)
    commit(repo, "the cases land on the target")
    git(repo, "checkout", "-q", "feature")
    code = checker.main(["--repo-root", str(repo), "--base-ref", "target"])
    captured = capsys.readouterr()
    out = captured.out + captured.err
    if code != 1 or f"agent {AGENT} is gated" not in out:
        pytest.fail(f"exit {code}\n{out}")


def test_the_security_agent_holds_every_case_in_one_split_with_the_tier() -> None:
    directory = ROOT / "evals/agents/security"
    data = json.loads((directory / "split.json").read_text(encoding="utf-8"))
    ids = sorted(p.name for p in directory.iterdir() if p.is_dir())
    if data != {"tier": "security", "splits": {"all": ids}}:
        pytest.fail(f"split.json does not hold every case in one split: {data}")


def test_the_tier_reaches_the_case_tree(repo: Path) -> None:
    ids = [f"verdict-S{i}" for i in range(1, 9)]
    write(repo, f"{CASES}/split.json", json.dumps({"tier": "security", "splits": {"all": ids}}))
    commit(repo, "split")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    if tree.tier != "security" or tree.problems:
        pytest.fail(f"tier {tree.tier}, problems {tree.problems}")


def test_a_split_that_misses_a_case_is_a_problem(repo: Path) -> None:
    write(
        repo,
        f"{CASES}/split.json",
        json.dumps({"tier": "security", "splits": {"all": ["verdict-S1"]}}),
    )
    commit(repo, "split")
    tree = cases_mod.read_tree(skills_mod.Git(repo), "HEAD", AGENT, "evals/agents")
    if not tree.problems:
        pytest.fail("an incomplete split passed")
