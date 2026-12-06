"""`evals/agents/run.py` refuses a paid pass without a matching owner read.

ADR-057 Amendment 2026-12-01 item 6. Every test that touches a hash uses a real temporary git
repository, because the hash is `git ls-tree` rows piped to `git hash-object`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import commit, git, write

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]
CASE = "evals/agents/qa/verdict-S1"
BOUND_FILES = 4  # two agents with a prompt and a grader each
TRUST_FILES = 2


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


def _record(root: Path, *, trust: bool = False) -> None:
    """Write `owner-read.json` for the current tree and commit it."""
    entry = {"hash": guard.read_hash(root)[0], "files": guard.read_hash(root)[1]}
    doc: dict[str, str | int | dict[str, str]] = dict(entry)
    if trust:
        doc["trust"] = {"hash": guard.read_hash(root, trust=True)[0]}
    write(root, "evals/agents/owner-read.json", json.dumps(doc))
    commit(root, "owner read")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a git repo with two agents, trust cases, a skill, and a recorded owner read.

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
        write(root, f"evals/agents/{agent}/verdict-S1/prompt.md", f"prompt {agent}")
        write(root, f"evals/agents/{agent}/verdict-S1/graders/g.md", f"grader {agent}")
    write(root, "evals/agents/_trust/cases/oracle/prompt.md", "oracle")
    write(root, "evals/agents/_trust/agents/zz-probe.md", "probe")
    write(root, "evals/agents/run.py", "# runner")
    write(root, ".claude/skills/demo/SKILL.md", "skill")
    commit(root, "base")
    _record(root)
    return root


def _refusal(root: Path, agent: str | None = "qa", *, trust: bool = False) -> str:
    return str(run.guards.owner_read_refusal(root, agent, trust=trust))


def _expect_refused(reason: str, *needles: str) -> None:
    if not reason:
        pytest.fail("the pass was not refused")
    for needle in needles:
        if needle not in reason:
            pytest.fail(f"{needle!r} missing from {reason!r}")


def test_the_hash_is_git_hash_object_over_the_filtered_ls_tree_rows(repo: Path) -> None:
    rows = git(repo, "ls-tree", "-r", "HEAD", "--", "evals/agents").splitlines()
    bound = [r for r in rows if "verdict-S1/" in r and "/_trust/" not in r]
    data = "".join(f"{r}\n" for r in bound).encode("utf-8")
    # git hash-object names a blob by the SHA-1 of its header and bytes.
    want = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
    got, count = guard.read_hash(repo)
    if (got, count) != (want, BOUND_FILES):
        pytest.fail(f"read_hash {(got, count)}, expected {(want, BOUND_FILES)}")


def test_an_edit_to_a_bound_file_changes_the_hash(repo: Path) -> None:
    before = guard.read_hash(repo)[0]
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    if guard.read_hash(repo)[0] == before:
        pytest.fail("a bound edit left the hash unchanged")


@pytest.mark.parametrize("rel", ["evals/agents/qa/split.json", "evals/agents/run.py"])
def test_a_file_outside_the_bound_paths_leaves_the_hash(repo: Path, rel: str) -> None:
    before = guard.read_hash(repo)
    write(repo, rel, "x")
    commit(repo, "outside")
    if guard.read_hash(repo) != before:
        pytest.fail(f"{rel} changed the hash")


def test_the_trust_files_are_a_separate_read(repo: Path) -> None:
    bound, trust = guard.read_hash(repo), guard.read_hash(repo, trust=True)
    if trust[1] != TRUST_FILES or trust[0] == bound[0]:
        pytest.fail(f"trust read {trust}, bound read {bound}")
    write(repo, "evals/agents/_trust/cases/oracle/prompt.md", "changed")
    commit(repo, "trust edit")
    if guard.read_hash(repo) != bound:
        pytest.fail("a trust edit changed the bound hash")


def test_an_older_ref_is_read_from_that_ref(repo: Path) -> None:
    old = git(repo, "rev-parse", "HEAD")
    before = guard.read_hash(repo)
    write(repo, f"{CASE}/prompt.md", "changed")
    commit(repo, "edit")
    if guard.read_hash(repo, old) != before:
        pytest.fail("the ref argument was ignored")


def test_a_directory_that_is_not_a_repository_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="git ls-tree"):
        guard.read_hash(tmp_path)


def test_a_git_that_cannot_start_raises_and_refuses(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(repo / "no-such-bin"))
    with pytest.raises(ValueError, match="git ls-tree"):
        guard.read_hash(repo)
    _expect_refused(_refusal(repo), "git status")


def test_the_committed_owner_read_matches_the_committed_tree() -> None:
    """The recorded value is what the ADR says `git ls-tree` prints at HEAD."""
    recorded = json.loads((REPO / "evals/agents/owner-read.json").read_text(encoding="utf-8"))
    got, count = guard.read_hash(REPO)
    if (got, count) != (recorded["hash"], recorded["files"]):
        pytest.fail(f"HEAD reads {(got, count)}, owner-read.json records {recorded}")
    for key, pattern in (("commit", r"[0-9a-f]{7,40}"), ("date", r"\d{4}-\d{2}-\d{2}")):
        if not re.fullmatch(pattern, str(recorded[key])):
            pytest.fail(f"owner-read.json {key} is malformed: {recorded}")


def test_the_committed_trust_read_matches_the_committed_trust_files() -> None:
    """The `trust` entry is what `git ls-tree` prints for `evals/agents/_trust/` at HEAD."""
    recorded = json.loads((REPO / "evals/agents/owner-read.json").read_text(encoding="utf-8"))
    trust = recorded["trust"]
    got, count = guard.read_hash(REPO, trust=True)
    if (got, count) != (trust["hash"], trust["files"]):
        pytest.fail(f"HEAD reads {(got, count)}, owner-read.json records {trust}")
    for key, pattern in (("commit", r"[0-9a-f]{7,40}"), ("date", r"\d{4}-\d{2}-\d{2}")):
        if not re.fullmatch(pattern, str(trust[key])):
            pytest.fail(f"owner-read.json trust {key} is malformed: {trust}")


def test_a_clean_tree_with_a_matching_read_is_not_refused(repo: Path) -> None:
    if _refusal(repo):
        pytest.fail(f"refused a clean tree: {_refusal(repo)}")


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
def test_a_nonregular_case_input_is_refused_even_with_a_matching_read(
    repo: Path, *, trust: bool
) -> None:
    prefix = "evals/agents/_trust/cases/oracle" if trust else f"{CASE}/graders"
    path = f"{prefix}/link.md"
    (repo / path).symlink_to(repo / "src/claude/agents/qa.md")
    commit(repo, "case link")
    _record(repo, trust=trust)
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
