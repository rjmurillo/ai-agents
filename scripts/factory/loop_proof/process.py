"""Run one program to its end, with a time limit."""

from __future__ import annotations

import asyncio
import os
import signal
from contextlib import suppress
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

NO_LIMIT = 1800.0


class ProgramError(RuntimeError):
    """A program that the harness needs ended with an error."""

    def __init__(self, command: Sequence[str], done: Done) -> None:
        detail = (done.err or done.out).strip()[-1500:]
        super().__init__(f"{' '.join(command)[:200]} ended with {done.code}: {detail}")
        self.done = done


class Done(NamedTuple):
    """How a program ended. The code is None when the time limit stopped it."""

    code: int | None
    out: str
    err: str


class Setup(NamedTuple):
    """Where and how a program runs."""

    folder: Path | None = None
    env: Mapping[str, str] | None = None
    text: str = ""
    seconds: float = NO_LIMIT


async def _run(command: Sequence[str], setup: Setup) -> Done:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=setup.folder,
        env=setup.env,
        start_new_session=True,
    )
    talk = asyncio.ensure_future(process.communicate(setup.text.encode()))
    code: int | None = None
    try:
        await asyncio.wait({talk}, timeout=setup.seconds)
        code = process.returncode if talk.done() else None
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        out, err = await talk
    return Done(code, out.decode(errors="replace"), err.decode(errors="replace"))


def run(command: Sequence[str], setup: Setup | None = None) -> Done:
    """Run a program to its end or to its time limit.

    Returns:
        The exit code and both outputs.
    """
    return asyncio.run(_run(command, setup or Setup()))


def check(command: Sequence[str], setup: Setup | None = None) -> str:
    """Run a program that must succeed.

    Returns:
        Its output.

    Raises:
        ProgramError: It ended with an error or reached the limit.
    """
    done = run(command, setup)
    if done.code != 0:
        raise ProgramError(command, done)
    return done.out.strip()
