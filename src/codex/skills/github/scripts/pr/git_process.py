#!/usr/bin/env python3
"""Run git for the pull request scripts with a limit on time and output.

Shared by commit_ancestry.py and fix_presence.py, which read commits and file names
that other people wrote. Stdlib only, so it runs under bare python3.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    # run_git for one repository: git arguments in, (returncode, stdout, stderr) out.
    Git = Callable[..., tuple[int, str, str]]

_GIT_TIMEOUT_SECONDS = 30
# A tree can name one subtree many times, so a small push can list a billion paths.
_MAX_OUTPUT_BYTES = 32 * 1024 * 1024
_POLL_SECONDS = 0.05


# Python encodes an argument for the locale, but git stores names as bytes, mostly UTF-8.
# Windows passes text to a process, so an argument stays as it is there.
def _encode(arg: str) -> str | bytes:
    if arg.isascii() or os.name == "nt":
        return arg
    return arg.encode("utf-8", errors="surrogateescape")


# Wait for the end. Returns why the process was stopped, or "" when it was not.
def _stop_at_limit(process: subprocess.Popen[bytes], output: IO[bytes], timeout: float) -> str:
    deadline = time.monotonic() + timeout
    reason = ""
    while not reason:
        try:
            process.wait(min(_POLL_SECONDS, timeout))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                reason = f"timed out after {timeout:.0f}s"
        if os.fstat(output.fileno()).st_size > _MAX_OUTPUT_BYTES:
            reason = f"printed more than {_MAX_OUTPUT_BYTES} bytes"
        if process.returncode is not None:
            return reason
    process.kill()
    process.wait()
    return reason


def run_git(
    repo_path: str,
    *args: str,
    timeout: float = _GIT_TIMEOUT_SECONDS,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run git with a limit on its time and on the size of its output.

    Returns:
        (returncode, stdout, stderr). A git that cannot start, or that reached a
        limit, gives rc -1 and the reason as stderr. The output is not decoded in
        text mode, which turns a carriage return into a newline. ``surrogateescape``
        keeps a file name that is not UTF-8 exact, so it can go back to git.
    """
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            command = ["git", "-C", repo_path, *map(_encode, args)]
            process = subprocess.Popen(command, stdout=output, stderr=errors, env=env)
        except (OSError, ValueError) as exc:
            return -1, "", f"git could not run: {exc}"
        reason = _stop_at_limit(process, output, timeout)
        if reason:
            return -1, "", f"git {args[0]} {reason}"
        output.seek(0)
        errors.seek(0)
        stdout = output.read().decode("utf-8", errors="surrogateescape")
        return process.returncode, stdout, errors.read().decode("utf-8", errors="replace")


def git_error(stderr: str) -> str:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return f"git-error: {lines[0]}" if lines else "git-error"
