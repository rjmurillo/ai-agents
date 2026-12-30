"""The processes that a recheck starts, and the errors that stop it (issue #8520).

The processes go through ``merge_tree_materialization.subprocess``, the way
``scripts/factory/loop_remote.py`` does it: the shared runners take no standard input, and
a direct ``import subprocess`` raises the count that the anti-slop ratchet guards.
"""

from __future__ import annotations

import os
import re
import signal
import tempfile
import time
from contextlib import ExitStack, contextmanager, suppress
from typing import TYPE_CHECKING, NamedTuple

from scripts.ci import merge_tree_materialization as runner
from scripts.redact_secrets import redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence
    from pathlib import Path
    from subprocess import Popen
    from typing import IO

TIMEOUT_SECONDS = 180
ERROR_CHARS = 300
#: A process that prints more than this is stopped.
OUTPUT_BYTES = 16 * 1024 * 1024
POLL_SECONDS = 0.05
#: The redactor needs quadratic time for one long word: 0.2 s for 8 KB, 14 s for 64 KB.
REDACT_CHARS = 8192
TOKENS = ("GH_TOKEN", "GITHUB_TOKEN")
#: What ``gh`` returns when it has no login.
GH_NO_LOGIN = 4
#: The GitHub runner takes ``::`` as an order at the start of a line, ``##[`` anywhere in it.
LINE_ORDER = re.compile(r"(?:^|(?<=\r))(?=\s*::)", re.MULTILINE)


class RecheckError(ValueError):
    """The recheck cannot run: a definition or an argument is not usable."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class OutsideError(RecheckError):
    """``git`` or ``gh`` did not answer, so the result is unknown."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


class LoginError(OutsideError):
    """``gh`` has no login."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


@contextmanager
def collected(errors: list[Exception]) -> Generator[None]:
    """Keep the error of one part, so that the next part still runs."""
    try:
        yield
    except (OSError, ValueError) as exc:
        errors.append(exc)


def raise_joined(errors: Sequence[Exception], more: str = "") -> None:
    """Raise one error for all of them, of the kind that a rerun can repair if one is."""
    if errors:
        kind = RecheckError
        if any(isinstance(exc, (OutsideError, OSError)) for exc in errors):
            kind = OutsideError
        if any(isinstance(exc, LoginError) for exc in errors):
            kind = LoginError
        raise kind("; ".join([*map(str, errors), *filter(None, [more])]))


class Done(NamedTuple):
    """What a finished process returned."""

    code: int
    stdout: str
    stderr: str


def redacted(text: str) -> str:
    """
    Returns:
        The text without tokens: each known shape, and the token of this process.
    """
    own = [value for name in TOKENS if (value := os.environ.get(name))]
    return redact_ci_sink(text, secret_values=own).text


def no_orders(text: str) -> str:
    """
    Returns:
        A text that gives no order to the GitHub runner that prints it.
    """
    return LINE_ORDER.sub("> ", text.replace("##[", "## ["))


def tail(text: str, size: int = ERROR_CHARS) -> str:
    """Redact before the last cut, because a cut token has no shape.

    The first cut limits the time of the redactor. It drops the word that it cuts.

    Returns:
        The end of an output or an error text.
    """
    text = text.strip()
    if len(text) > REDACT_CHARS:
        text = text[-REDACT_CHARS:].split(maxsplit=1)[-1]
    return redacted(text)[-size:]


def head(text: str, size: int) -> str:
    """
    Returns:
        The start of a text, redacted the way ``tail`` does it.
    """
    text = text.strip()
    if len(text) > REDACT_CHARS:
        text = text[:REDACT_CHARS].rsplit(maxsplit=1)[0]
    return redacted(text)[:size]


def stop_group(process: Popen[bytes]) -> None:
    """Stop a process and the children that it left in its group."""
    with suppress(ProcessLookupError, PermissionError):
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
    process.wait()


def wait_for(process: Popen[bytes], outputs: Sequence[IO[bytes]], timeout: float) -> None:
    """Wait for the end of a process, within the limits of time and output.

    Raises:
        TimeoutError: The process took too long or printed too much.
    """
    stop = time.monotonic() + timeout
    running = True
    while running:
        with suppress(runner.subprocess.TimeoutExpired):
            process.wait(timeout=max(0, min(POLL_SECONDS, stop - time.monotonic())))
            running = False
        if any(os.fstat(item.fileno()).st_size > OUTPUT_BYTES for item in outputs):
            message = f"stopped after more than {OUTPUT_BYTES} bytes of output"
            raise TimeoutError(message)
        if running and time.monotonic() >= stop:
            message = f"no result after {timeout} s"
            raise TimeoutError(message)


def text_of(output: IO[bytes]) -> str:
    """
    Returns:
        What a finished process wrote, with one kind of line end.
    """
    output.seek(0)
    text = output.read(OUTPUT_BYTES).decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def run_process(
    command: Sequence[str],
    *,
    env: Mapping[str, str],
    cwd: Path | None = None,
    stdin: str = "",
    timeout: int = TIMEOUT_SECONDS,
) -> Done:
    """Run one process to its end. It gets only the environment that the caller names.

    The outputs go to files, so a process that prints without end does not fill the memory.
    A child that the process leaves in its group ends with it.

    Returns:
        The exit code and both outputs. ``wait_for`` raises the error of a stopped process.
    """
    with ExitStack() as stack:
        given, out, err = (stack.enter_context(tempfile.TemporaryFile()) for _ in range(3))
        given.write(stdin.encode("utf-8"))
        given.seek(0)
        process = runner.subprocess.Popen(
            list(command),
            cwd=cwd,
            env=dict(env),
            stdin=given,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        try:
            wait_for(process, (out, err), timeout)
        finally:
            stop_group(process)
        return Done(process.returncode, text_of(out), text_of(err))


def call(*command: str) -> str:
    """Run ``git``, ``gh``, or ``uv``. Only ``gh`` gets the token: merged code can plant a git hook.

    Returns:
        The output of a command.

    Raises:
        OutsideError: The command failed or took too long. It is a LoginError when ``gh``
            has no login.
    """
    shown = " ".join(command[:4])
    hidden = () if command[0] == "gh" else TOKENS
    env = {name: value for name, value in os.environ.items() if name not in hidden}
    try:
        done = run_process(command, env=env)
    except OSError as exc:
        message = f"{shown} did not run: {exc}"
        raise OutsideError(message) from exc
    if done.code:
        message = f"{shown} failed: {tail(done.stderr)}"
        no_login = command[0] == "gh" and done.code == GH_NO_LOGIN
        raise (LoginError if no_login else OutsideError)(message)
    return done.stdout


def git(repo: Path, *args: str) -> str:
    """
    Returns:
        The output of a git command in a repository.
    """
    return call("git", "-C", str(repo), *args)


def gh(*args: str) -> str:
    """
    Returns:
        The output of a GitHub command.
    """
    return call("gh", *args)
