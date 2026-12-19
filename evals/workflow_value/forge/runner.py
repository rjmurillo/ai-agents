"""The one `Popen` call site of the forge package and the command runner of the tests.

Tests and the workflow-value harness start their commands through `run_command`
or `run_attached`. `tests/bash_runner.py` re-exports them, so a test imports them from
there. This module imports nothing from `tests`, so a sandbox copy of the forge package
works alone.

Two modules call `subprocess` directly, because they run inside a jail and cannot import
this one: `wv_isolation_probe_script.py` and `wv_relay_launcher.py`.
Scripts outside `evals/workflow_value` and `tests` have their own call sites.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import threading
import time
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

CommandResult = subprocess.CompletedProcess[str]
RunTimeout = subprocess.TimeoutExpired
# The most time that `supervise.py` spends to kill and reap what a call left.
CLEANUP_SECONDS = 10.0
# The time that a tracked process group has to end after `SIGTERM`, before `SIGKILL`. It is the
# cleanup bound of the supervisor plus a margin, so the kill cannot cut a cleanup short.
TERM_SECONDS = CLEANUP_SECONDS + 2.0


class Start(NamedTuple):
    """Where and how one command starts.

    `live`, when set, tracks the process: its own session, so `Live.close` can kill the whole
    group, and a refused start after the close.
    """

    cwd: Path | None
    env: dict[str, str] | None
    timeout: int | None
    stdin_text: str | None
    live: Live | None = None


class RunClosedError(Exception):
    """A process start was refused, because its `Live` set was closed."""

    def __init__(self, message: str = "the process set is closed") -> None:
        super().__init__(message)
        self.message = message


class Live:
    """The processes that one owner started and that have not ended.

    A long-lived server gives each start the same `Live` (through `Start.live`). `close` stops
    new starts, waits a bound for the running ones, then kills and reaps the rest, so no process
    outlives its owner.
    """

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._children: set[subprocess.Popen[str]] = set()
        self._closed = False

    @property
    def closed(self) -> bool:
        """Whether `close` has run, so that no new process starts."""
        with self._changed:
            return self._closed

    def count(self) -> int:
        """Count the processes that are running now.

        Returns:
            The number of tracked processes that have not ended.
        """
        with self._changed:
            return len(self._children)

    def spawn(self, popen: Callable[[], subprocess.Popen[str]]) -> subprocess.Popen[str]:
        """Start a process with `popen` and track it, unless `close` has run.

        Returns:
            The running process.

        Raises:
            RunClosedError: When `close` has run. `popen` is not called.
        """
        with self._changed:
            if self._closed:
                raise RunClosedError
            child = popen()
            self._children.add(child)
            return child

    def finish(self, child: subprocess.Popen[str]) -> None:
        """Stop tracking `child`, which has ended or was killed."""
        with self._changed:
            self._children.discard(child)
            self._changed.notify_all()

    def close(self, grace: float) -> int:
        """Refuse new starts, wait up to `grace` seconds, then kill and reap what still runs.

        A second call kills what a first call left. It never raises.

        Returns:
            The number of processes this call killed.
        """
        deadline = time.monotonic() + grace
        with self._changed:
            self._closed = True
            while self._children and (left := deadline - time.monotonic()) > 0:
                self._changed.wait(left)
            survivors = list(self._children)
        _end_group(survivors)
        return len(survivors)


def _signal_group(child: subprocess.Popen[str], number: int) -> None:
    """Send signal `number` to the process group of `child`, which led its own session."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(child.pid, number)


def _end_group(children: list[subprocess.Popen[str]]) -> None:
    """End tracked processes and reap them, with a stop signal first and a kill after it.

    `SIGTERM` goes to each process group first, and `TERM_SECONDS` is the time to end. A call
    runs under `supervise.py`, which on `SIGTERM` kills every process that the call left, also
    one in another process group or session. `SIGKILL` then goes to what still runs.
    """
    for child in children:
        _signal_group(child, signal.SIGTERM)
    deadline = time.monotonic() + TERM_SECONDS
    for child in children:
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(max(0.0, deadline - time.monotonic()))
    for child in children:
        _signal_group(child, signal.SIGKILL)
        with contextlib.suppress(ProcessLookupError):
            child.kill()
        child.wait()


def _spawn(args: list[str], start: Start, *, capture: bool) -> subprocess.Popen[str]:
    """Start `args` once. This is the only `subprocess.Popen` call of the repository.

    Returns:
        The running process. Its input is a pipe when `start.stdin_text` is set, and its output
        and error are pipes when `capture` is True.
    """

    def popen() -> subprocess.Popen[str]:
        return subprocess.Popen(
            args,
            cwd=start.cwd,
            env=start.env,
            stdin=subprocess.PIPE if start.stdin_text is not None else None,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=start.live is not None,
        )

    return start.live.spawn(popen) if start.live is not None else popen()


def _run(args: list[str], start: Start, *, capture: bool) -> CommandResult:
    """Run `args` once, like `subprocess.run` with `check=False` and the text options.

    Returns:
        The completed process. `stdout` and `stderr` are `None` when `capture` is False.
    """
    with _spawn(args, start, capture=capture) as child:
        try:
            out, err = child.communicate(start.stdin_text, timeout=start.timeout)
        except BaseException:
            if start.live is not None:
                _end_group([child])
            else:
                child.kill()
            raise
        finally:
            if start.live is not None:
                start.live.finish(child)
        return CommandResult(args, child.returncode, out, err)


def run_start(args: list[str], start: Start) -> CommandResult:
    """Run `args` with captured text output, started as `start` says.

    A command that passes `start.timeout` is killed and raises `RunTimeout`. A start after
    `start.live` was closed raises `RunClosedError`.

    Returns:
        The completed process. A process that `Live.close` killed has a negative return code.
    """
    return _run(args, start, capture=True)


def run_command(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = 60,
    stdin_text: str | None = None,
) -> CommandResult:
    """Run `args` with captured text output and optional stdin text.

    A non-zero exit does not raise. `timeout=None` sets no limit. A command that runs past
    the limit is killed and raises `RunTimeout`.

    Returns:
        The completed process, with `stdout` and `stderr` as text.
    """
    return _run(args, Start(cwd, env, timeout, stdin_text), capture=True)


def run_attached(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = None,
) -> CommandResult:
    """Run `args` with the stdin, stdout, and stderr of the caller.

    A non-zero exit does not raise. With no `timeout` there is no time limit. A command that
    runs past the limit is killed and raises `RunTimeout`.

    Returns:
        The completed process. `stdout` and `stderr` are `None`.
    """
    return _run(args, Start(cwd, env, timeout, None), capture=False)
