"""Run one command to its end or its time limit, for the debug record."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
from tempfile import TemporaryFile
from typing import IO, TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from pathlib import Path

OUTPUT_HALF = 10_000_000
TAIL_LINES = 30
TAIL_CHARS = 3000
STOP_SECONDS = 30.0
POSIX = os.name == "posix"


class RefusedError(Exception):
    """The step cannot be done: bad input, a bad record, or a program that failed."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"debug_record: {reason}")


class Finished(NamedTuple):
    """What a command left. The code is None when it hit the time limit."""

    code: int | None
    out: bytes
    err: bytes


async def _stop(child: asyncio.subprocess.Process) -> None:
    # Children too: a hang must leave nothing behind.
    if POSIX:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGKILL)
    else:
        with contextlib.suppress(OSError):
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/F",
                "/T",
                "/PID",
                str(child.pid),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait({asyncio.ensure_future(killer.wait())}, timeout=STOP_SECONDS)
        with contextlib.suppress(ProcessLookupError):
            child.kill()
    await child.wait()


async def _run(
    argv: list[str],
    limit: float,
    streams: tuple[IO[bytes], IO[bytes] | int],
    place: tuple[Path | None, dict[str, str] | None],
) -> int | None:
    child = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=streams[0],
        stderr=streams[1],
        cwd=place[0],
        env=place[1],
        start_new_session=POSIX,
    )
    try:
        await asyncio.wait({asyncio.ensure_future(child.wait())}, timeout=limit)
        return child.returncode
    finally:
        # On POSIX also after a normal end: the command can leave a child running.
        if POSIX or child.returncode is None:
            await _stop(child)


def run_tool(argv: list[str], limit: float, cwd: Path, env: dict[str, str] | None) -> Finished:
    """Run a helper program and keep its two streams apart.

    Returns:
        The exit code and both streams.
    """
    with TemporaryFile() as out, TemporaryFile() as err:
        code = asyncio.run(_run(argv, limit, (out, err), (cwd, env)))
        out.seek(0)
        err.seek(0)
        return Finished(code, out.read(), err.read())


def run_check(argv: list[str], limit: float) -> tuple[int | None, str]:
    """Run the user's command once, with its two streams in one text.

    Returns:
        The exit code, or None at the time limit, and the output.

    Raises:
        RefusedError: The program is missing or cannot run.
    """
    # A file, not a pipe: a grandchild that keeps a pipe open would block the read.
    with TemporaryFile() as output:
        streams = (output, asyncio.subprocess.STDOUT)
        try:
            code = asyncio.run(_run(argv, limit, streams, (None, None)))
        except (OSError, ValueError) as error:
            hint = "" if POSIX else ". Windows needs the full name, such as npm.cmd"
            message = f"cannot start {argv[0]!r}: {error}{hint}"
            raise RefusedError(message) from error
        return code, _read(output)


def _read(output: IO[bytes]) -> str:
    # A very large output keeps its two ends.
    size = output.seek(0, os.SEEK_END)
    output.seek(0)
    data = output.read(OUTPUT_HALF)
    if size > OUTPUT_HALF:
        output.seek(max(OUTPUT_HALF, size - OUTPUT_HALF))
        data += b"\n" + output.read()
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def tail(text: str) -> str:
    """Cut a text to what a reader needs.

    Returns:
        The last lines.
    """
    return "\n".join(text.splitlines()[-TAIL_LINES:])[-TAIL_CHARS:]
