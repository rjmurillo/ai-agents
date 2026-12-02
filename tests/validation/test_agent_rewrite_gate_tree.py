"""The agent gate holds when the case tree or the agent file goes away (ADR-057 amendment item 4).

An agent is skipped for want of a case tree only when no tree is present at HEAD, at the merge
base, or at the base ref, for the agent or for a deleted agent it may replace. These tests reuse
the throwaway repository of ``test_agent_rewrite_gate.py``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import checker, commit, git, write
from tests.validation.test_agent_rewrite_gate import (
    AGENT,
    AGENT_FILE,
    CASES,
    EDITED,
    EVID,
    _run,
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
