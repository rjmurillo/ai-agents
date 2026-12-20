"""`evals/agents/run.py` enforces mechanical tree and staging invariants on paid passes.

ADR-057 Amendment 2026-12-17 retired human `owner-read.json` attestation while retaining clean
tree, regular tracked input, case layout, and gitignored file guards.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import (
    TRUST_PROBE,
    TRUST_PROMPT,
    VERDICT_PROMPT,
    commit,
    git,
    write,
)

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]
CASE = "evals/agents/qa/verdict-S1"


def _load(name: str, relative: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (spec and spec.loader):
        pytest.fail(f"cannot load {relative}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load("agent_owner_read_run", "evals/agents/run.py")
sys.path.insert(0, str(REPO / "scripts" / "validation"))
guard = importlib.import_module("skill_rewrite_owner_read")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a minimal committed git repo with two agents, trust cases, and a skill.

    Returns:
        The repository root.
    """
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    write(root, "src/claude/.claude-plugin/plugin.json", "{}")
    for agent in ("qa", "critic"):
        write(root, f"src/claude/agents/{agent}.md", "agent")
        write(root, f"evals/agents/{agent}/verdict-S1/prompt.md", VERDICT_PROMPT)
        write(root, f"evals/agents/{agent}/verdict-S1/graders/g.md", f"grader {agent}")
    write(root, "evals/agents/_trust/cases/oracle/prompt.md", TRUST_PROMPT)
    write(root, "evals/agents/_trust/agents/zz-probe.md", TRUST_PROBE)
    write(root, "evals/agents/run.py", "# runner")
    write(root, ".claude/skills/demo/SKILL.md", "skill")
    commit(root, "base")
    return root


def _refusal(root: Path, agent: str | None = "qa", *, trust: bool = False) -> str:
    return str(run.guards.owner_read_refusal(root, agent, trust=trust))


def _expect_refused(reason: str, *needles: str) -> None:
    if not reason:
        pytest.fail("the pass was not refused")
    for needle in needles:
        if needle not in reason:
            pytest.fail(f"{needle!r} missing from {reason!r}")


def test_a_git_that_cannot_start_refuses(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(repo / "no-such-bin"))
    _expect_refused(_refusal(repo), "git status")


def test_a_clean_committed_case_edit_needs_no_owner_read(repo: Path) -> None:
    write(repo, f"{CASE}/prompt.md", VERDICT_PROMPT + "Edited case body.\n")
    commit(repo, "edit case")
    if _refusal(repo):
        pytest.fail(f"refused a clean tree without owner-read.json: {_refusal(repo)}")


def test_a_clean_committed_trust_edit_needs_no_owner_read(repo: Path) -> None:
    write(repo, "evals/agents/_trust/agents/zz-probe.md", TRUST_PROBE + "Edited body.\n")
    commit(repo, "edit trust")
    reason = _refusal(repo, None, trust=True)
    if reason:
        pytest.fail(f"refused a clean trust tree without owner-read.json: {reason}")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_a_tracked_nonregular_plugin_input_is_refused(repo: Path) -> None:
    (repo / "src/claude/link.md").symlink_to(repo / "src/claude/agents/qa.md")
    commit(repo, "plugin link")
    _expect_refused(_refusal(repo), "non-regular tracked inputs", "src/claude/link.md")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
@pytest.mark.parametrize("trust", [False, True])
@pytest.mark.parametrize("inputs", ["plugin", "cases"])
def test_stager_refuses_nonregular_inputs(
    repo: Path, tmp_path: Path, inputs: str, *, trust: bool
) -> None:
    case_prefix = "evals/agents/_trust/cases/oracle" if trust else CASE
    prefix = "src/claude" if inputs == "plugin" else case_prefix
    (repo / prefix / "link.md").symlink_to(repo / "src/claude/agents/qa.md")
    work = tmp_path / "work"
    builder = run.build_trust_root if trust else run.build_agent_root
    args = (repo, work) if trust else (repo, work, "qa")
    with pytest.raises(ValueError, match="non-regular inputs"):
        builder(*args)


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
@pytest.mark.parametrize("trust", [False, True])
def test_a_nonregular_case_input_is_refused(repo: Path, *, trust: bool) -> None:
    prefix = "evals/agents/_trust/cases/oracle" if trust else f"{CASE}/graders"
    path = f"{prefix}/link.md"
    (repo / path).symlink_to(repo / "src/claude/agents/qa.md")
    commit(repo, "case link")
    _expect_refused(
        _refusal(repo, None if trust else "qa", trust=trust), path, "non-regular tracked inputs"
    )


@pytest.mark.parametrize("path", ["missing", "src/claude/agents/qa.md"])
def test_regular_files_requires_a_tracked_directory(repo: Path, path: str) -> None:
    blobs = importlib.import_module("skill_rewrite_blobs")
    with pytest.raises(blobs.GitError):
        blobs.regular_files(blobs.Git(repo), "HEAD", f"{path}/")


def test_trust_root_requires_a_directory(tmp_path: Path) -> None:
    write(tmp_path, "evals/agents/_trust", "file")
    with pytest.raises(ValueError, match="non-regular inputs"):
        run.build_trust_root(tmp_path, tmp_path / "work")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_trust_root_rejects_a_linked_repo(repo: Path, tmp_path: Path) -> None:
    linked = tmp_path / "linked"
    linked.symlink_to(repo, target_is_directory=True)
    with pytest.raises(ValueError, match="non-regular inputs"):
        run.build_trust_root(linked, tmp_path / "work")
