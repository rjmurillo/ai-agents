"""A hook job's git read killed by SIGKILL leaves no stale index.lock (issue #7846).

``git status`` takes the worktree's ``index.lock`` while it collects changes, to
save refreshed stat data afterwards. A timeout that kills it with SIGKILL leaves
the lock behind, and the next git write there fails with "Another git process
seems to be running". The pre-push scans run ``git status`` in every registered
worktree under a ``subprocess`` timeout, which kills on expiry.

The fixture kills the outer ``git status`` at a fixed point, with no timing: the
outer repository has a submodule whose clean filter runs while the outer git
waits on the submodule's own status. The filter records whether the outer lock
exists, then sends SIGKILL to the outer git. The first test is the negative
control: a plain ``git status`` killed this way leaves the lock.
"""

from __future__ import annotations

import importlib
import os
import shlex
import signal
import sys
import textwrap
from pathlib import Path
from unittest import mock

import pytest

from scripts.ci.merge_tree_materialization import run_git
from scripts.maintenance import gc_worktrees
from scripts.validation import check_serena_memory_worktree_scope as scope_scan
from scripts.validation import lefthook_runner as runner
from tests.lib.expectations import expect, expect_equal

# The runner imports its sibling by bare name; read the constant from that module.
_OUTPUT_ENV = importlib.import_module(runner.run_hook_with_report.__module__).OUTPUT_ENV
# subprocess reports a child killed by a signal as the negative signal number.
_KILLED = -signal.SIGKILL
# The hook job below exits with the signal number that killed its git.
_JOB_STATUS = int(signal.SIGKILL)

pytestmark = pytest.mark.skipif(
    not Path("/proc/self/stat").exists(), reason="the kill filter walks /proc"
)

_KILL_FILTER = textwrap.dedent(
    """\
    import os, shutil, signal, sys
    from pathlib import Path

    outer, lock, mark = sys.argv[1:4]
    pid, victim = os.getppid(), None
    while pid > 1:
        try:
            comm = Path(f"/proc/{pid}/comm").read_text().strip()
            cwd = os.path.realpath(f"/proc/{pid}/cwd")
            stat = Path(f"/proc/{pid}/stat").read_text()
        except OSError:
            break
        if comm == "git" and cwd == os.path.realpath(outer):
            victim = pid
            break
        pid = int(stat.rsplit(")", 1)[1].split()[1])
    held = "held" if os.path.exists(lock) else "free"
    try:
        # Only the first run counts: git can clean the same file more than once.
        with open(mark, "x", encoding="utf-8") as first:
            first.write(f"{held} {'killed' if victim else 'missed'}\\n")
    except FileExistsError:
        victim = None
    if victim:
        os.kill(victim, signal.SIGKILL)
    shutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer)
    """
)


def _git(cwd: Path, *args: str) -> None:
    # CI runners have no git identity, so the rig's commits name one.
    identity = ("-c", "user.name=Lock Rig", "-c", "user.email=lock-rig@example.invalid")
    result = run_git(cwd, *identity, "-c", "protocol.file.allow=always", *args)
    expect(result.returncode == 0, result.stderr)


def _lock(outer: Path) -> Path:
    return outer / ".git" / "index.lock"


def _observed(outer: Path) -> str:
    # What the filter saw: the lock state, then whether it killed git.
    return (outer.parent / "mark").read_text(encoding="utf-8").strip()


@pytest.fixture
def outer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # A hook-launched pytest inherits GIT_OPTIONAL_LOCKS=0 from the runner.
    monkeypatch.delenv(runner.OPTIONAL_LOCKS_ENV, raising=False)
    sub = tmp_path / "sub"
    sub.mkdir()
    _git(sub, "init", "-q")
    (sub / ".gitattributes").write_text("f filter=kill\n", encoding="utf-8")
    (sub / "f").write_text("x\n", encoding="utf-8")
    _git(sub, "add", ".")
    _git(sub, "commit", "-qm", "sub")

    repo = tmp_path / "outer"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a").write_text("y\n", encoding="utf-8")
    _git(repo, "add", "a")
    _git(repo, "commit", "-qm", "a")
    _git(repo, "submodule", "add", "-q", str(sub), ".serena/memories/sub")
    _git(repo, "commit", "-qm", "sub")
    # A linked worktree lets the scope scan reach the outer checkout as a sibling.
    _git(repo, "worktree", "add", "-q", str(tmp_path / "current"))

    script = tmp_path / "kill_filter.py"
    script.write_text(_KILL_FILTER, encoding="utf-8")
    argv = [sys.executable, script, repo, _lock(repo), tmp_path / "mark"]
    clean = shlex.join(str(part) for part in argv)
    _git(repo / ".serena/memories/sub", "config", "filter.kill.clean", clean)
    # A stat-dirty file makes the submodule's status run the clean filter.
    os.utime(repo / ".serena/memories/sub/f", (978_307_200, 978_307_200))
    return repo


def test_a_plain_status_killed_mid_collect_leaves_the_lock(outer: Path) -> None:
    """Negative control: the rig reproduces the stale lock from the issue."""
    result = run_git(outer, "status", "--porcelain")

    expect_equal(result.returncode, _KILLED)
    expect_equal(_observed(outer), "held killed")
    expect(_lock(outer).exists(), "the killed status left no lock")


def test_the_serena_scope_scan_killed_mid_collect_leaves_no_lock(outer: Path) -> None:
    report = scope_scan.build_scope_report(outer.parent / "current")

    expect_equal(report.unreadable_worktrees, 1)
    expect_equal(_observed(outer), "free killed")
    expect(not _lock(outer).exists(), "the killed scan left a stale lock")


def test_the_worktree_gc_status_killed_mid_collect_leaves_no_lock(outer: Path) -> None:
    with pytest.raises(RuntimeError):
        gc_worktrees.has_uncommitted_changes(str(outer))

    expect_equal(_observed(outer), "free killed")
    expect(not _lock(outer).exists(), "the killed status left a stale lock")


_JOB = "import subprocess, sys; sys.exit(-subprocess.run(['git', 'status']).returncode)"


@pytest.mark.parametrize(
    ("hook", "lefthook_output"),
    [("pre-commit", None), ("pre-commit", "failure"), ("pre-push", None)],
    ids=["report", "plain", "pre-push-report"],
)
def test_a_hook_job_status_killed_mid_collect_leaves_no_lock(
    outer: Path,
    monkeypatch: pytest.MonkeyPatch,
    hook: str,
    lefthook_output: str | None,
) -> None:
    """A job's bare ``git status`` inherits the runner's setting, on every run path.

    ``LEFTHOOK_OUTPUT`` selects the path: unset runs the failure report, set runs
    the plain child. The pre-push report builds its own child environment, so it
    is a separate case. The caller's ``GIT_OPTIONAL_LOCKS=1`` is overridden for
    the job and restored afterwards.
    """
    monkeypatch.chdir(outer)
    monkeypatch.setenv(runner.OPTIONAL_LOCKS_ENV, "1")
    if lefthook_output is None:
        monkeypatch.delenv(_OUTPUT_ENV, raising=False)
    else:
        monkeypatch.setenv(_OUTPUT_ENV, lefthook_output)

    with (
        mock.patch.object(runner, "resolve_command", return_value=[sys.executable, "-c", _JOB]),
        mock.patch.object(runner, "recorded_stdin", return_value=None),
    ):
        status = runner.main(["run", hook])

    expect_equal(status, _JOB_STATUS)
    expect_equal(_observed(outer), "free killed")
    expect(not _lock(outer).exists(), "the killed job left a stale lock")
    expect_equal(os.environ[runner.OPTIONAL_LOCKS_ENV], "1")


def test_the_runner_removes_the_setting_when_the_caller_had_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(runner.OPTIONAL_LOCKS_ENV, raising=False)
    seen: list[str | None] = []

    def _record(*_args: list[str] | bytes | None) -> int:
        seen.append(os.environ.get(runner.OPTIONAL_LOCKS_ENV))
        return 0

    with (
        mock.patch.object(runner, "resolve_command", return_value=["lefthook"]),
        mock.patch.object(runner, "_run_lefthook", side_effect=_record),
    ):
        expect_equal(runner.main(["run", "pre-commit"]), 0)

    expect_equal(seen, ["0"])
    expect(runner.OPTIONAL_LOCKS_ENV not in os.environ, "the runner leaked the setting")
