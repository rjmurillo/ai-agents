"""The ``job-start`` and ``job-wait`` subcommands: a command that outlives the agent's limit.

A gate command can wait for hours in a host queue. A harness stops each command at its
own time limit, and the cycle then loses the result. A job runs in its own session, so
the agent can wait for it again after such a stop. The job holds a file lock for as
long as it runs: the lock says whether it runs, and it refuses a second start.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import cast

from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    REPO_ROOT,
    JsonObject,
    LoopError,
    load_json_strict,
)
from scripts.factory.loop_gate_log import only_ratchets_stopped_at_limit
from scripts.factory.loop_job_runner import LOCK_FILE

if sys.platform != "win32":
    import fcntl

JOBS = REPO_ROOT / ".project-toolkit/scratch/loop-jobs"
RUNNER = Path(__file__).with_name("loop_job_runner.py")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
POLL_SECONDS = 5.0
TAIL_CHARS = 3000
SIGNAL_BASE = 128
LAST_SIGNAL = 64
# Claude Code stops a background command after 30 minutes unless the call asks for more.
DEFAULT_WAIT_MINUTES = 25


def job_name(text: str) -> str:
    """Parse a job name that is safe as a folder name, for argparse.

    Returns:
        The name.

    Raises:
        argparse.ArgumentTypeError: When the name has another character or is too long.
    """
    if NAME_RE.fullmatch(text):
        return text
    message = f"{text!r} must match {NAME_RE.pattern}"
    raise argparse.ArgumentTypeError(message)


def _take_lock(folder: Path, name: str = "lock") -> int:
    """Take a lock of the job.

    Returns:
        The open file that holds the lock.

    Raises:
        LoopError: Exit 2 on a host without POSIX file locks.
        BlockingIOError: While the job runs.
    """
    if sys.platform == "win32":
        raise LoopError(EXIT_CONFIG, "loop jobs need a POSIX host")
    opened = os.open(folder / name, os.O_RDWR | os.O_CREAT, 0o600)
    # Above the numbers that the runner gets, so that no copy at its start replaces a lock.
    lock = fcntl.fcntl(opened, fcntl.F_DUPFD_CLOEXEC, LOCK_FILE + 2)
    os.close(opened)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock)
        raise
    return lock


def _read_exit_code(folder: Path) -> int | None:
    try:
        text = (folder / "result.json").read_text("utf-8")
    except FileNotFoundError:
        return None
    return cast("int", cast("JsonObject", load_json_strict(text))["exit_code"])


def _is_verdict(exit_code: int | None) -> bool:
    """Tell whether the command itself ended with this code.

    Returns:
        False without a code, and when a signal stopped the command or a program that a
        wrapper such as `uv run` started (128 plus the signal).
    """
    return exit_code is not None and (
        0 <= exit_code <= SIGNAL_BASE or exit_code > SIGNAL_BASE + LAST_SIGNAL
    )


def _take_locks(folder: Path) -> tuple[int, int]:
    """Take the job's lock and a second one that the next command holds too.

    A process that a finished command left behind can still hold the old second lock, so a
    job with a verdict gets a new file. Without a verdict, the holder can be the command:
    a signal can stop a wrapper and leave the program that it started.

    Returns:
        The open files that hold the locks.

    Raises:
        BlockingIOError: While the job runs, or its command does after the runner was killed.
    """
    job = _take_lock(folder)
    if _is_verdict(_read_exit_code(folder)):
        (folder / "command-lock").unlink(missing_ok=True)
    try:
        return job, _take_lock(folder, "command-lock")
    except BlockingIOError:
        os.close(job)
        raise


def cmd_job_start(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Start the command in its own session, unless a job with this name still runs.

    Returns:
        The exit code and the job's name, process, and log.

    Raises:
        LoopError: Exit 1 when the job still runs.
    """
    folder = JOBS / args.name
    folder.mkdir(parents=True, exist_ok=True)
    try:
        locks = _take_locks(folder)
    except BlockingIOError as exc:
        message = f"job {args.name} still runs; wait for it with job-wait"
        raise LoopError(EXIT_LOGIC, message) from exc
    log, result = folder / "log", folder / "result.json"
    try:
        result.unlink(missing_ok=True)
        pid = os.posix_spawn(
            sys.executable,
            [sys.executable, str(RUNNER), str(result), *args.argv],
            os.environ,
            file_actions=[
                (os.POSIX_SPAWN_OPEN, 0, os.devnull, os.O_RDONLY, 0),
                (os.POSIX_SPAWN_OPEN, 1, log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
                (os.POSIX_SPAWN_DUP2, 1, 2),
                *((os.POSIX_SPAWN_DUP2, lock, LOCK_FILE + i) for i, lock in enumerate(locks)),
            ],
        )
    finally:
        for lock in locks:
            os.close(lock)
    return EXIT_OK, {"job": args.name, "state": "running", "pid": pid, "log": str(log)}


def _state_without_verdict(folder: Path) -> str:
    try:
        os.close(_take_lock(folder, "command-lock"))
    except BlockingIOError:
        return "running"  # Only the runner or a wrapper was killed.
    return "lost"


def _read(folder: Path) -> tuple[int, JsonObject]:
    """Read a job once.

    Returns:
        Exit 0 for a command that passed, 1 for one that failed, and 3 for a job that
        still runs or that ended with no verdict, with the job's state. A job that failed
        also says whether the time limit of the count ratchets was the only cause.
    """
    log = folder / "log"
    report: JsonObject = {"job": folder.name, "log": str(log)}
    try:
        os.close(_take_lock(folder))
    except BlockingIOError:
        return EXIT_EXTERNAL, {**report, "state": "running"}
    output = log.read_text(encoding="utf-8", errors="replace")
    report["tail"] = output[-TAIL_CHARS:]
    exit_code = _read_exit_code(folder)
    if exit_code is not None:
        report["exit_code"] = exit_code
    if not _is_verdict(exit_code):
        return EXIT_EXTERNAL, {**report, "state": _state_without_verdict(folder)}
    report["state"] = "finished"
    if not exit_code:
        return EXIT_OK, report
    report["only_ratchets_at_limit"] = only_ratchets_stopped_at_limit(output)
    return EXIT_LOGIC, report


def cmd_job_wait(args: argparse.Namespace) -> tuple[int, JsonObject]:
    """Wait for a job for a limited time. The job runs on when the wait ends first.

    Returns:
        The last read of the job, see ``_read``.

    Raises:
        LoopError: Exit 2 for a job that nobody started.
    """
    folder = JOBS / args.name
    if not (folder / "log").exists():
        raise LoopError(EXIT_CONFIG, f"no job {args.name}; start it with job-start")
    end = time.monotonic() + args.minutes * 60
    code, report = _read(folder)
    while report["state"] == "running" and time.monotonic() < end:
        time.sleep(POLL_SECONDS)
        code, report = _read(folder)
    return code, report
