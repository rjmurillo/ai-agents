#!/usr/bin/env python3
"""Run git for the pull request scripts with a limit on time and output.

Shared by commit_ancestry.py and fix_presence.py, which read commits and file names
that other people wrote. Stdlib only, so it runs under bare python3.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    # run_git for one repository: git arguments in, (returncode, stdout, stderr) out.
    Git = Callable[..., tuple[int, str, str]]

_GIT_TIMEOUT_SECONDS = 30
# A tree can name one subtree many times, so a small push can list a billion paths.
_MAX_OUTPUT_BYTES = 32 * 1024 * 1024


# Python encodes an argument for the locale, but git stores names as bytes, mostly UTF-8.
# Windows passes text to a process, so an argument stays as it is there.
def _encode(arg: str) -> str | bytes:
    if arg.isascii() or os.name == "nt":
        return arg
    return arg.encode("utf-8", errors="surrogateescape")


# Read one stream in its own thread, so that a full pipe cannot block the other one.
# Past the limit nobody needs the rest, and the kill also ends the other stream.
def _start_reader(
    process: subprocess.Popen[bytes], stream: IO[bytes]
) -> tuple[threading.Thread, list[bytes]]:
    read: list[bytes] = []

    def run() -> None:
        with stream:
            read.append(stream.read(_MAX_OUTPUT_BYTES + 1))
        if len(read[0]) > _MAX_OUTPUT_BYTES:
            process.kill()

    # A child of git can hold the pipe open after git is gone. Do not wait for it.
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, read


def _collect(process: subprocess.Popen[bytes], timeout: float) -> tuple[int, bytes, bytes] | str:
    """Wait for the process, at most ``timeout`` seconds.

    Returns:
        (returncode, stdout, stderr), or the reason why there is no complete output.
    """
    deadline = time.monotonic() + timeout
    late = f"timed out after {timeout:.0f}s"
    streams = [stream for stream in (process.stdout, process.stderr) if stream]
    readers = [_start_reader(process, stream) for stream in streams]
    for thread, _ in readers:
        thread.join(max(0.0, deadline - time.monotonic()))
    if any(thread.is_alive() for thread, _ in readers):
        return late
    stdout, stderr = (read[0] for _, read in readers)
    if max(len(stdout), len(stderr)) > _MAX_OUTPUT_BYTES:
        return f"printed more than {_MAX_OUTPUT_BYTES} bytes"
    try:  # A process can close both streams and still run.
        return process.wait(max(0.0, deadline - time.monotonic())), stdout, stderr
    except subprocess.TimeoutExpired:
        return late


def run_git(
    repo_path: str,
    *args: str,
    timeout: float = _GIT_TIMEOUT_SECONDS,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run git with a limit on its time and on the size of each output stream.

    Returns:
        (returncode, stdout, stderr). A git that cannot start, or that reached a
        limit, gives rc -1 and the reason as stderr. The output is not decoded in
        text mode, which turns a carriage return into a newline. ``surrogateescape``
        keeps a file name that is not UTF-8 exact, so it can go back to git.
    """
    try:
        command = ["git", "-C", repo_path, *map(_encode, args)]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    except (OSError, ValueError) as exc:
        return -1, "", f"git could not run: {exc}"
    try:
        result = _collect(process, timeout)
    finally:
        process.kill()  # Does nothing after a normal end.
        process.wait()
    if isinstance(result, str):
        return -1, "", f"git {args[0]} {result}"
    returncode, stdout, stderr = result
    text = stdout.decode("utf-8", errors="surrogateescape")
    return returncode, text, stderr.decode("utf-8", errors="replace")


def git_error(stderr: str) -> str:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return f"git-error: {lines[0]}" if lines else "git-error"
