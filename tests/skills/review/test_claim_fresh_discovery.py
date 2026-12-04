"""Git directory discovery and the default key in ``claim_fresh_invocation.py``.

The script starts no child process, so it reads ``.git``, ``gitdir:`` and
``commondir`` itself. These tests compare its answer with ``git rev-parse`` in
real repositories (main worktree, subdirectory, linked worktree, separate git
dir) and check the environment variables and stubs that change discovery.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from claim_fresh_helpers import (
    expect,
    expect_in,
    git,
    isolate,
    load_script,
    make_repo,
    run_cli,
)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")

REFTABLE_MIN_GIT = (2, 45)

mod = load_script()


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolate(tmp_path, monkeypatch)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def _common_dir_from_git(cwd: Path) -> Path:
    return Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()


def _git_version(cwd: Path) -> tuple[int, int]:
    found = re.search(r"(\d+)\.(\d+)", git(cwd, "--version"))
    if found is None:
        pytest.fail("cannot read the git version")
    return int(found.group(1)), int(found.group(2))


@pytest.mark.parametrize("where", ["root", "subdir", "worktree"])
def test_common_dir_matches_git(repo: Path, tmp_path: Path, where: str) -> None:
    target = repo
    if where == "subdir":
        target = repo / "sub"
        target.mkdir()
    elif where == "worktree":
        target = tmp_path / "wt"
        git(repo, "worktree", "add", "-q", "-b", "w", str(target))
    found = mod.find_git_dir(target)
    if found is None:
        pytest.fail(f"no git dir found for {target}")
    expect(found, Path(git(target, "rev-parse", "--absolute-git-dir")).resolve())
    expect(mod.common_dir(found), _common_dir_from_git(target))


def test_gitdir_file_without_commondir_is_its_own_common_dir(tmp_path: Path) -> None:
    store = tmp_path / "modules" / "child"
    child = tmp_path / "child"
    store.parent.mkdir()
    git(tmp_path, "init", "-q", "--separate-git-dir", str(store), str(child))
    found = mod.find_git_dir(child)
    if found is None:
        pytest.fail("no git dir found")
    expect(found, store.resolve())
    expect(mod.common_dir(found), _common_dir_from_git(child))


def test_linked_worktree_default_key_is_its_own_branch(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "feat/brief-b", str(other))
    code, payload, _ = run_cli(mod, capsys, "claim", "--repo", str(other))
    expect(code, mod.EXIT_OK)
    expect(payload["key"], "feat/brief-b")


def test_unborn_branch_has_a_default_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty"
    git(tmp_path, "init", "-q", "-b", "main", str(empty))
    code, payload, _ = run_cli(mod, capsys, "claim", "--repo", str(empty))
    expect(code, mod.EXIT_OK)
    expect(payload["key"], "main")


def test_reftable_head_stub_is_no_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    if _git_version(tmp_path) < REFTABLE_MIN_GIT:
        pytest.skip("git is too old to create a reftable repository")
    table = tmp_path / "table"
    git(tmp_path, "init", "-q", "--ref-format=reftable", "-b", "feat/x", str(table))
    code, _, err = run_cli(mod, capsys, "claim", "--repo", str(table))
    expect(code, mod.EXIT_CONFIG)
    expect_in("reftable", err)


def test_git_dir_environment_is_honored(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    expect(mod.find_git_dir(tmp_path), (repo / ".git").resolve())


def test_git_dir_environment_naming_no_repository_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", str(tmp_path))
    expect(mod.find_git_dir(tmp_path), None)


def test_git_common_dir_environment_is_honored(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_COMMON_DIR", str(tmp_path))
    expect(mod.common_dir(repo / ".git"), tmp_path.resolve())


def test_decoy_dot_git_directory_is_skipped(repo: Path) -> None:
    decoy = repo / "vendor" / "pkg"
    (decoy / ".git").mkdir(parents=True)
    expect(mod.find_git_dir(decoy), (repo / ".git").resolve())


def test_decoy_with_objects_refs_and_a_bad_head_is_skipped(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    decoy = repo / "vendor" / "pkg"
    for sub in ("objects", "refs"):
        (decoy / ".git" / sub).mkdir(parents=True)
    (decoy / ".git" / "HEAD").write_text("garbage\n", encoding="utf-8")
    expect(mod.find_git_dir(decoy), (repo / ".git").resolve())
    code, payload, _ = run_cli(mod, capsys, "claim", "--key", "brief-1", "--repo", str(decoy))
    expect(code, mod.EXIT_OK)
    expect(Path(payload["path"]).parent, (repo / ".git" / mod.RECORD_DIR).resolve())


def test_dot_git_file_without_gitdir_line_is_not_a_repository(tmp_path: Path) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_text("not a pointer\n", encoding="utf-8")
    expect(mod.find_git_dir(broken), None)


def test_gitdir_pointing_at_no_repository_is_rejected(tmp_path: Path) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_text(f"gitdir: {tmp_path}\n", encoding="utf-8")
    expect(mod.find_git_dir(broken), None)


def test_dot_git_file_that_is_not_utf8_exits_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / ".git").write_bytes(b"gitdir: \xff\n")
    code, _, err = run_cli(mod, capsys, "claim", "--key", "x", "--repo", str(broken))
    expect(code, mod.EXIT_EXTERNAL)
    expect_in("record state unknown", err)


def test_ceiling_stops_discovery(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = repo / "sub"
    sub.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(repo))
    expect(run_cli(mod, capsys, "claim", "--key", "x", "--repo", str(sub))[0], mod.EXIT_CONFIG)
