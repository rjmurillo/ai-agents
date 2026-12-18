"""The one subprocess call site of the repository.

Tests and the workflow-value harness start every command through `run_command`
or `run_attached`. `tests/bash_runner.py` re-exports them, so a test imports
them from there. This module imports nothing from `tests`, so a sandbox copy of
the forge package works alone.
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
        for child in survivors:
            _kill(child, tracked=True)
        return len(survivors)


def _kill(child: subprocess.Popen[str], *, tracked: bool) -> None:
    """Kill `child`, and its whole process group when it has its own session, then reap it."""
    if tracked:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(child.pid, signal.SIGKILL)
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
            stdin=None if start.stdin_text is None else subprocess.PIPE,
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
            _kill(child, tracked=start.live is not None)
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

    A non-zero exit does not raise. `timeout=None` sets no limit.

    Returns:
        The completed process, with `stdout` and `stderr` as text.

    Raises:
        RunTimeout: The limit passed before the command ended.
    """
    return _run(args, Start(cwd, env, timeout, stdin_text), capture=True)


def run_attached(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> CommandResult:
    """Run `args` with the stdin, stdout, and stderr of the caller and no time limit.

    A non-zero exit does not raise.

    Returns:
        The completed process. `stdout` and `stderr` are `None`.
    """
    return _run(args, Start(cwd, env, None, None), capture=False)
