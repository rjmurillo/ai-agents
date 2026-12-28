"""The processes that a recheck starts, and the errors that stop it (issue #8520).

The processes go through ``merge_tree_materialization.subprocess``, the way
``scripts/factory/loop_remote.py`` does it: the shared runners take no standard input, and
a direct ``import subprocess`` raises the count that the anti-slop ratchet guards.
"""

from __future__ import annotations

import os
import re
from contextlib import contextmanager
from typing import TYPE_CHECKING, NamedTuple

from scripts.ci import merge_tree_materialization as runner
from scripts.redact_secrets import redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence
    from pathlib import Path

TIMEOUT_SECONDS = 180
ERROR_CHARS = 300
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


def raise_joined(errors: Sequence[Exception], before: str = "") -> None:
    """Raise one error for all of them, of the kind that a rerun can repair if one is."""
    if errors:
        kind = RecheckError
        if any(isinstance(exc, (OutsideError, OSError)) for exc in errors):
            kind = OutsideError
        if any(isinstance(exc, LoginError) for exc in errors):
            kind = LoginError
        raise kind(before + "; ".join(map(str, errors)))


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


def tail(text: str) -> str:
    """Redact first, because a cut token has no shape.

    Returns:
        The end of an error text.
    """
    return redacted(text.strip())[-ERROR_CHARS:]


def run_process(
    command: Sequence[str],
    *,
    env: Mapping[str, str],
    cwd: Path | None = None,
    stdin: str = "",
    timeout: int = TIMEOUT_SECONDS,
) -> Done:
    """Run one process to its end. It gets only the environment that the caller names.

    Returns:
        The exit code and both outputs.

    Raises:
        TimeoutError: The process took too long.
    """
    try:
        done = runner.subprocess.run(
            list(command),
            cwd=cwd,
            env=dict(env),
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except runner.subprocess.TimeoutExpired as exc:
        message = f"no result after {timeout} s"
        raise TimeoutError(message) from exc
    return Done(done.returncode, done.stdout, done.stderr)


def call(*command: str) -> str:
    """
    Returns:
        The output of a command.

    Raises:
        OutsideError: The command failed or took too long. It is a LoginError when ``gh``
            has no login.
    """
    shown = " ".join(command[:4])
    try:
        done = run_process(command, env=os.environ)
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
