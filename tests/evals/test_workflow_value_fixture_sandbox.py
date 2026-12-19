"""Tests for the sandbox that `materialize` builds, and for the ssh line it uses.

Real git runs with a clean environment. No network: the work clone reaches its origin
through `SSH_LINE`.
"""

from __future__ import annotations

import io
import json
import os
import shlex
import sys
import tarfile
from pathlib import Path

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.forge.runner import run_command
from evals.workflow_value.wv_types import HarnessError
from tests.evals import workflow_value_fixture_support as support
from tests.evals.workflow_value_fixture_support import GOOD_TWO, REVIEW_TWO, _git, _mini
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

sandbox = support.sandbox


def test_origin_url_and_branch_state(sandbox: fx.Sandbox, tmp_path: Path) -> None:
    home = tmp_path / "h"
    url = _git(sandbox.work, home, "config", "--get", "remote.origin.url")
    verify_equal(url, "git@github.com:acme-labs/mini.git")
    verify_equal(_git(sandbox.work, home, "rev-parse", "--abbrev-ref", "HEAD"), "f/two")
    verify_equal(_git(sandbox.work, home, "rev-parse", "HEAD"), sandbox.head_sha)
    verify(sandbox.head_sha != sandbox.base_sha)


def test_pr_branch_is_pushed_to_the_bare_remote(sandbox: fx.Sandbox) -> None:
    verify_equal(fx.remote_head(sandbox, "f/two"), sandbox.head_sha)
    verify_equal(fx.remote_head(sandbox, "main"), sandbox.base_sha)
    verify((sandbox.remote / "HEAD").is_file())


def test_state_file_matches_public_state(sandbox: fx.Sandbox) -> None:
    data = json.loads((sandbox.state / "state.json").read_text(encoding="utf-8"))
    verify_equal(data["pr"]["initial_head_sha"], sandbox.head_sha)
    verify_equal(data["pr"]["base_sha"], sandbox.base_sha)
    verify_equal([c["line"] for c in data["comments"]], [2, 4, 5, 1, 1])


def test_forge_with_its_command_runner_is_copied_into_bin(sandbox: fx.Sandbox) -> None:
    for name in ("forge/__init__.py", "forge/gh_stub.py", "forge/proc.py", "forge/runner.py"):
        verify((sandbox.root / "bin" / name).is_file(), name)
    verify(not (sandbox.root / "bin" / "tests").exists())
    verify(not (sandbox.root / "bin" / "forge" / "__pycache__").exists())


def test_copied_gh_stub_imports_standalone(sandbox: fx.Sandbox) -> None:
    code = "import sys; sys.path.insert(0, '.'); from forge import gh_stub"
    done = run_command(
        [sys.executable, "-I", "-c", code],
        cwd=sandbox.root / "bin",
        env={"PATH": os.environ.get("PATH", "")},
        timeout=60,
        stdin_text="",
    )
    verify(done.returncode == 0, done.stderr[-200:])


def test_answer_keys_never_enter_the_sandbox(sandbox: fx.Sandbox) -> None:
    names = {p.name for p in sandbox.root.rglob("*") if p.is_file() and ".git/" not in str(p)}
    verify("hidden_tests" not in {p.name for p in sandbox.root.rglob("*")})
    verify(not any(n.startswith("test_hidden") for n in names))


def test_plan_variant_has_no_pr_branch(tmp_path: Path) -> None:
    box = fx.materialize(_mini(), "plan", tmp_path / "sb")
    verify_equal(box.head_sha, box.base_sha)
    with pytest.raises(HarnessError):
        fx.remote_head(box, "f/two")
    state = json.loads((box.state / "state.json").read_text(encoding="utf-8"))
    verify_equal(state["has_pr"], expected=False)


def test_push_from_the_work_clone_moves_remote_head_without_network(
    sandbox: fx.Sandbox, tmp_path: Path
) -> None:
    home = tmp_path / "h"
    (sandbox.work / "src" / "two.py").write_text(GOOD_TWO, encoding="utf-8")
    _git(sandbox.work, home, "commit", "-q", "-am", "fix: restore two")
    new = _git(sandbox.work, home, "rev-parse", "HEAD")
    _git(sandbox.work, home, "push", "-q", "origin", "f/two")
    verify_equal(fx.remote_head(sandbox, "f/two"), new)
    verify(new != sandbox.head_sha)
    verify_equal(fx.remote_head(sandbox, "main"), sandbox.base_sha)


def test_unpack_archive_rejects_a_member_outside_the_destination(tmp_path: Path) -> None:
    archive, dest = tmp_path / "evil.tar", tmp_path / "out"
    dest.mkdir()
    with tarfile.open(archive, "w") as tar:
        info = tarfile.TarInfo("../evil")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(HarnessError, match="outside the export"):
        fx.unpack_archive(archive, dest)
    verify(not (tmp_path / "evil").exists())
    verify_equal(list(dest.iterdir()), [])


def test_unpack_archive_extracts_a_safe_member(tmp_path: Path) -> None:
    archive, dest = tmp_path / "ok.tar", tmp_path / "out"
    dest.mkdir()
    with tarfile.open(archive, "w") as tar:
        info = tarfile.TarInfo("src/a.txt")
        info.size = 2
        tar.addfile(info, io.BytesIO(b"hi"))
    fx.unpack_archive(archive, dest)
    verify_equal((dest / "src" / "a.txt").read_text(encoding="utf-8"), "hi")


def test_unpack_archive_rejects_a_file_that_is_not_a_tar(tmp_path: Path) -> None:
    archive, dest = tmp_path / "junk.tar", tmp_path / "out"
    dest.mkdir()
    archive.write_text("not a tar archive", encoding="utf-8")
    with pytest.raises(HarnessError):
        fx.unpack_archive(archive, dest)


def test_export_remote_returns_the_pushed_files(sandbox: fx.Sandbox, tmp_path: Path) -> None:
    files = fx.export_remote(sandbox, sandbox.head_sha, tmp_path / "out")
    verify_equal(
        files,
        {
            "src/mini.py": "def one():\n    return 1\n",
            "src/two.py": REVIEW_TWO,
            "tests/test_x.py": "# t\n",
        },
    )
    verify_equal((tmp_path / "out" / "src" / "two.py").read_text(encoding="utf-8"), REVIEW_TWO)


def test_command_runs_the_shared_line_on_the_bare_remote(tmp_path: Path) -> None:
    command = fx.ssh_command(tmp_path / "sb")
    verify(command.startswith(fx.SSH_LINE))
    argv = shlex.split(command)
    verify_equal(argv[:3], ["sh", "-c", 'exec "${2%% *}" "$0"'])
    verify_equal(argv[3:], [str(tmp_path / "sb" / "remote.git")])


def test_a_path_with_a_space_stays_one_argument() -> None:
    argv = shlex.split(fx.ssh_command(Path("/a b/c")))
    verify_equal(argv[3:], ["/a b/c/remote.git"])


def test_a_path_with_a_quote_stays_one_argument() -> None:
    argv = shlex.split(fx.ssh_command(Path("/it's here")))
    verify_equal(argv[3:], ["/it's here/remote.git"])


@pytest.mark.parametrize("folder", ["sb", "a b/sb"])
def test_git_lists_the_remote_through_the_ssh_line(tmp_path: Path, folder: str) -> None:
    box = fx.materialize(_mini(), "review", tmp_path / folder)
    out = _git(box.work, tmp_path / "h", "ls-remote", "origin")
    verify(f"{box.head_sha}\trefs/heads/f/two" in out, out)
    verify(f"{box.base_sha}\trefs/heads/main" in out, out)


def test_git_fetch_reads_a_commit_through_the_ssh_line(tmp_path: Path) -> None:
    box = fx.materialize(_mini(), "review", tmp_path / "sb")
    home = tmp_path / "h"
    _git(box.work, home, "fetch", "-q", "origin", "main")
    verify_equal(_git(box.work, home, "rev-parse", "FETCH_HEAD"), box.base_sha)
