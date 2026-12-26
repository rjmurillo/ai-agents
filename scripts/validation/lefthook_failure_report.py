#!/usr/bin/env python3
"""Run a Lefthook hook and close a failure with the stage, job, and rerun command.

Used by ``lefthook_runner.py`` for ``run <hook>`` (issue #6734, item 5).
``lefthook.yml`` used to set ``output: false``, so a failed hook said "exit status
1" and never named the failing job. It now sets ``output: [failure]``, and
Lefthook lists each failed job. This module forwards Lefthook's output line by
line, reads the failed job names from it, and ends a failed run with one block
that names the hook, each failed job, and the command that reruns just that job.
The job's own output (file, line, finding) is printed unchanged above the block.
A caller that sets ``LEFTHOOK_OUTPUT`` owns the output and gets Lefthook's
behavior untouched (:func:`should_report`).

Standard library only: this runs when the project environment may be broken.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

OUTPUT_ENV = "LEFTHOOK_OUTPUT"
CLAUDE_AUTH_NOTICE_FILE_ENV = "AI_AGENTS_CLAUDE_AUTH_NOTICE_FILE"
CLAUDE_AUTH_SKIP_PREFIX = "Claude OAuth session expired or could not authenticate for "
CLAUDE_SMOKE_SKIP_NOTICE = (
    "Claude smoke: skipped probes because Claude could not authenticate. "
    "Sign in to Claude to run those probes locally."
)
RUNBOOK_PATH = "docs/runbooks/local-hook-failure.md"
# Seconds an interrupted Lefthook gets to exit after SIGTERM before it is killed.
TERMINATE_GRACE_SECONDS = 5.0
# Both formats stay: min_version in lefthook.yml is 2.1.10, and lefthook_runner.py
# falls back to any installed binary.
# Up to 2.2: "<boxing glove> <name>[: <reason>] (<n> seconds)".
_FAILED_JOB = re.compile(r"^\s*\U0001F94A (?P<name>.+?) \(\d+(?:\.\d+)? seconds?\)\s*$")
# From 2.3: a closing table row, "  <ballot x> <name>  <dot> <duration> <dot> <reason>",
# indented two more spaces per group level. A job that never started has a row
# here and nowhere else. The dot separator is required, so a job's own "x" lines
# are less likely to be read as rows.
# tests/test_lefthook_runner_real_binary.py runs both patterns' current side.
_FAILED_ROW = re.compile(r"^(?: {2})+\u2717 (?P<name>\S.*?) +\u00b7 (?P<meta>.*?)\s*$")
_DURATION = re.compile(r"^(?:<1ms|\d+ms|\d+\.\d+s)$")
# An unnamed group is "group (<n>)" or, from 2.3, "group #<n>". `--job` cannot
# select either.
_UNNAMED_GROUP = re.compile(r"^group (?:\(\d+\)|#\d+)$")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _redact_url(argument: str) -> str:
    """Return ``argument`` with any URL credential, query, and fragment removed.

    ``scheme://user:token@host`` carries a credential. A password may hold a raw
    ``@``, ``/``, ``?`` or ``#``, and a URL parser would then end the authority
    early and leave part of it in the path. So the cut is textual: everything
    from ``://`` to the last ``@`` in the whole string is dropped, then any query
    or fragment, since either can hold a token too. A path that holds an ``@``
    loses more than it needs to, which is safe. Any non-URL argument is
    returned unchanged.
    """
    scheme, separator, rest = argument.partition("://")
    if not separator or not scheme or any(c.isspace() for c in scheme):
        return argument
    rest = rest.rpartition("@")[2]
    for marker in ("?", "#"):
        rest = rest.partition(marker)[0]
    return f"{scheme}://{rest}"


def should_report(arguments: Sequence[str]) -> bool:
    """Return True for a ``run <hook>`` call whose output this module owns."""
    return hook_name(arguments) is not None and OUTPUT_ENV not in os.environ


def hook_name(arguments: Sequence[str]) -> str | None:
    """Return the hook of a ``run <hook> ...`` invocation, else None."""
    if len(arguments) >= 2 and arguments[0] == "run" and not arguments[1].startswith("-"):
        return arguments[1]
    return None


def _failed_job(line: str) -> tuple[str, bool] | None:
    """Read a failed-job line.

    Returns:
        The job name and whether the line gives a reason, or None for any
        other line.
    """
    row = _FAILED_ROW.match(line)
    if row is not None:
        parts = row.group("meta").split(" \u00b7 ")
        return row.group("name"), any(_DURATION.match(part) is None for part in parts)
    match = _FAILED_JOB.match(line)
    if match is None:
        return None
    name, separator, _reason = match.group("name").partition(": ")
    return name, bool(separator)


def split_output(text: str) -> tuple[str, list[str]]:
    """Split Lefthook ``failure`` output into the text to show and failed jobs.

    A failed-job line is removed because the report that follows lists the job
    with a rerun command. A line that carries a reason, such as ``exit status
    128`` for a job that never started, stays in the text: nothing else says why
    the job failed. A job name holds no ``": "``
    (``tests/test_lefthook_runner_failure_report.py`` pins that for
    ``lefthook.yml``).
    """
    shown: list[str] = []
    jobs: list[str] = []
    for line in text.splitlines(keepends=True):
        failed = _failed_job(_ANSI.sub("", line))
        if failed is None:
            shown.append(line)
            continue
        name, has_reason = failed
        if has_reason:
            shown.append(line)
        if _UNNAMED_GROUP.match(name) is None and name not in jobs:
            jobs.append(name)
    return "".join(shown), jobs


def _rerun_command(
    command: Sequence[str], arguments: Sequence[str], job: str | None, refs: Sequence[str]
) -> str:
    """Return a shell command that reruns the hook, or one job of it.

    A pre-push hook reads its ref lines from stdin, and without them it runs
    nothing and exits 0. The recorded lines are replayed so the rerun fails the
    same way. Git passes the remote URL as a hook argument, and a URL may carry a
    token (``https://user:token@host``), so userinfo is dropped from the printed
    arguments. The rerun still works: the hook uses the remote name.
    """
    hook, rest = arguments[1], [_redact_url(a) for a in arguments[2:]]
    parts = [*command, "run", hook, *(["--job", job] if job else []), *rest]
    rerun = shlex.join(parts)
    if refs:
        return f"printf '%s\\n' {shlex.join(refs)} | {rerun}"
    return rerun


def failure_report(
    command: Sequence[str],
    arguments: Sequence[str],
    status: int,
    jobs: Sequence[str],
    refs: Sequence[str],
) -> str:
    """Return the closing block for a failed ``run <hook>``: stage, job, runbook, rerun.

    Every failed job is listed, because a job left out is a failure the reader
    never sees.
    """
    lines = [f"lefthook_runner: {arguments[1]} FAILED (exit {status})"]
    for job in jobs:
        lines.append(f"  job: {job}")
        lines.append(f"  rerun: {_rerun_command(command, arguments, job, refs)}")
    if not jobs:
        lines.append("  job: not reported by Lefthook")
    lines.append(f"  runbook: {RUNBOOK_PATH}")
    # A job rerun skips the jobs that ran before it (pre-pr-validation assumes the
    # fast-stage jobs passed), so the whole hook is the rerun to trust before a push.
    lines.append(f"  rerun hook: {_rerun_command(command, arguments, None, refs)}")
    return "\n".join(lines) + "\n"


class ChildStartError(Exception):
    """Lefthook could not be started. Other I/O errors are not start failures."""


def _feed_stdin(stream: IO[bytes], data: bytes) -> None:
    """Write the recorded stdin to the child, then close it."""
    try:
        stream.write(data)
    except OSError:
        pass  # The child exited or never read stdin; its exit status is the result.
    finally:
        try:
            stream.close()
        except OSError:
            pass


def recorded_stdin(hook: str | None) -> bytes | None:
    """Return the pre-push ref lines git wrote to stdin, else None."""
    if hook == "pre-push" and sys.stdin is not None and not sys.stdin.isatty():
        data: bytes = sys.stdin.buffer.read()
        return data
    return None


def _replace_unencodable_output() -> None:
    """Make the console replace characters it cannot encode instead of raising.

    Job text may hold characters a non-UTF-8 console cannot encode.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")


def _stop(process: subprocess.Popen[bytes]) -> None:
    """End a child that is still running: SIGTERM, then SIGKILL after a grace period."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    except KeyboardInterrupt:
        # A second interrupt during the grace period must not leave the child running.
        process.kill()
        raise


def _show_claude_smoke_notice(marker: Path) -> None:
    try:
        marker.stat()
    except FileNotFoundError:
        return
    except OSError as error:
        print(f"lefthook_runner: cannot read the Claude smoke notice: {error}", file=sys.stderr)
    else:
        print(CLAUDE_SMOKE_SKIP_NOTICE, file=sys.stderr)


@contextmanager
def _claude_smoke_notice_env(hook: str | None) -> Generator[dict[str, str] | None]:
    """Carry an actual pytest auth skip past Lefthook's failure-only output.

    Yields:
        A child environment with the notice path, or None to inherit the environment.
    """
    if hook != "pre-push":
        yield None
        return
    try:
        directory = tempfile.TemporaryDirectory(prefix="lefthook-smoke-")
    except OSError as error:
        print(f"lefthook_runner: cannot prepare the Claude smoke notice: {error}", file=sys.stderr)
        yield None
        return
    marker = Path(directory.name) / "claude-auth-skipped"
    try:
        yield {**os.environ, CLAUDE_AUTH_NOTICE_FILE_ENV: str(marker)}
        _show_claude_smoke_notice(marker)
    finally:
        try:
            directory.cleanup()
        except OSError as error:
            print(
                f"lefthook_runner: cannot clean up the Claude smoke notice: {error}",
                file=sys.stderr,
            )


def run_hook_with_report(
    command: Sequence[str],
    arguments: Sequence[str],
    stdin_bytes: bytes | None,
    child_arguments: Sequence[str] | None = None,
    rerun_command: Sequence[str] | None = None,
) -> int:
    """Run ``run <hook>`` and report any failed job.

    ``stdin_bytes`` is what git wrote to the hook's stdin (see
    :func:`recorded_stdin`), replayed to Lefthook. ``child_arguments``, when
    given, are what Lefthook receives instead of ``arguments``: for pre-push they
    add the file list, which stays out of the printed rerun commands because it
    can be long.
    ``rerun_command`` replaces ``command`` in those printed commands. A pre-push
    rerun must go through the runner, which rebuilds the file list; raw Lefthook
    skips every job when HEAD is level with its push base (issue #6884).

    Output is forwarded line by line as Lefthook writes it, so a job that fails
    early shows its text while slower jobs still run, and an interrupt keeps
    what was already printed. Raises :class:`ChildStartError` when Lefthook does
    not start; any other I/O error propagates.
    """
    refs = stdin_bytes.decode("utf-8", errors="replace").splitlines() if stdin_bytes else []
    _replace_unencodable_output()
    sys.stdout.flush()
    with _claude_smoke_notice_env(hook_name(arguments)) as env:
        argv = arguments if child_arguments is None else child_arguments
        status, jobs = _stream_hook([*command, *argv], stdin_bytes, env)
    if status != 0:
        rerun = command if rerun_command is None else rerun_command
        sys.stderr.write(failure_report(rerun, arguments, status, jobs, refs))
    return status


def _stream_hook(
    argv: Sequence[str], stdin_bytes: bytes | None, env: dict[str, str] | None
) -> tuple[int, list[str]]:
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE if stdin_bytes is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
        )
    except OSError as error:
        raise ChildStartError(str(error)) from error
    if stdin_bytes is not None and process.stdin is not None:
        threading.Thread(target=_feed_stdin, args=(process.stdin, stdin_bytes), daemon=True).start()
    jobs: list[str] = []
    try:
        for raw in process.stdout or ():
            shown, found = split_output(raw.decode("utf-8", errors="replace"))
            jobs.extend(name for name in found if name not in jobs)
            sys.stdout.write(shown)
            sys.stdout.flush()
        status = process.wait()
    finally:
        _stop(process)
    return status, jobs
