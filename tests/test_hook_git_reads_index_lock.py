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
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import pytest

from scripts.maintenance import gc_worktrees
from scripts.validation import check_serena_memory_worktree_scope as scope_scan
from scripts.validation import lefthook_runner as runner

# The runner imports its sibling by bare name; read the constant from that module.
_OUTPUT_ENV = importlib.import_module(runner.run_hook_with_report.__module__).OUTPUT_ENV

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


@dataclass(frozen=True)
class KillRig:
    """An outer worktree whose next ``git status`` is killed while it collects."""

    outer: Path
    mark: Path

    @property
    def lock(self) -> Path:
        return self.outer / ".git" / "index.lock"

    def arm(self) -> None:
        """Make the submodule file stat-dirty so the next status runs the filter."""
        self.mark.unlink(missing_ok=True)
        self.lock.unlink(missing_ok=True)
        os.utime(self.outer / ".serena/memories/sub/f", (978_307_200, 978_307_200))

    def observed(self) -> str:
        """Return what the filter saw: the lock state, then whether it killed git."""
        return self.mark.read_text(encoding="utf-8").strip()


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "protocol.file.allow=always", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> KillRig:
    # A hook-launched pytest inherits GIT_OPTIONAL_LOCKS=0 from the runner.
    monkeypatch.delenv(runner.OPTIONAL_LOCKS_ENV, raising=False)
    sub = tmp_path / "sub"
    sub.mkdir()
    _git(sub, "init", "-q")
    (sub / ".gitattributes").write_text("f filter=kill\n", encoding="utf-8")
    (sub / "f").write_text("x\n", encoding="utf-8")
    _git(sub, "add", ".")
    _git(sub, "commit", "-qm", "sub")

    outer = tmp_path / "outer"
    outer.mkdir()
    _git(outer, "init", "-q")
    (outer / "a").write_text("y\n", encoding="utf-8")
    _git(outer, "add", "a")
    _git(outer, "commit", "-qm", "a")
    _git(outer, "submodule", "add", "-q", str(sub), ".serena/memories/sub")
    _git(outer, "commit", "-qm", "sub")

    script = tmp_path / "kill_filter.py"
    script.write_text(_KILL_FILTER, encoding="utf-8")
    mark = tmp_path / "mark"
    clean = f"{sys.executable} {script} {outer} {outer / '.git' / 'index.lock'} {mark}"
    _git(outer / ".serena/memories/sub", "config", "filter.kill.clean", clean)
    built = KillRig(outer=outer, mark=mark)
    built.arm()
    return built


def test_a_plain_status_killed_mid_collect_leaves_the_lock(rig: KillRig) -> None:
    """Negative control: the rig reproduces the stale lock from the issue."""
    result = subprocess.run(
        ["git", "status", "--porcelain"], cwd=rig.outer, capture_output=True, check=False
    )

    assert result.returncode == -9
    assert rig.observed() == "held killed"
    assert rig.lock.exists()


def test_the_serena_scope_scan_killed_mid_collect_leaves_no_lock(rig: KillRig) -> None:
    stray, unreadable = scope_scan._stray_files_in(str(rig.outer))

    assert (stray, unreadable) == ([], True)
    assert rig.observed() == "free killed"
    assert not rig.lock.exists()


def test_the_worktree_gc_status_killed_mid_collect_leaves_no_lock(rig: KillRig) -> None:
    with pytest.raises(RuntimeError):
        gc_worktrees.has_uncommitted_changes(str(rig.outer))

    assert rig.observed() == "free killed"
    assert not rig.lock.exists()


_JOB = "import subprocess, sys; sys.exit(-subprocess.run(['git', 'status']).returncode)"


@pytest.mark.parametrize(
    ("hook", "lefthook_output"),
    [("pre-commit", None), ("pre-commit", "failure"), ("pre-push", None)],
    ids=["report", "plain", "pre-push-report"],
)
def test_a_hook_job_status_killed_mid_collect_leaves_no_lock(
    rig: KillRig,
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
    monkeypatch.chdir(rig.outer)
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

    assert status == 9
    assert rig.observed() == "free killed"
    assert not rig.lock.exists()
    assert os.environ[runner.OPTIONAL_LOCKS_ENV] == "1"


def test_the_runner_removes_the_setting_when_the_caller_had_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(runner.OPTIONAL_LOCKS_ENV, raising=False)
    seen: list[str | None] = []

    def _record(*_args: object, **_kwargs: object) -> int:
        seen.append(os.environ.get(runner.OPTIONAL_LOCKS_ENV))
        return 0

    with (
        mock.patch.object(runner, "resolve_command", return_value=["lefthook"]),
        mock.patch.object(runner, "_run_lefthook", side_effect=_record),
    ):
        assert runner.main(["run", "pre-commit"]) == 0

    assert seen == ["0"]
    assert runner.OPTIONAL_LOCKS_ENV not in os.environ
