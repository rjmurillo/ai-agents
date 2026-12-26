"""Run one command to its end or its time limit, for debug_record.py."""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from typing import IO

OUTPUT_HALF = 10_000_000
TAIL_LINES = 30
TAIL_CHARS = 3000


class CannotStartError(Exception):
    """The command does not exist or cannot run."""


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Kill the command and its children, so a hang leaves nothing behind."""
    if os.name == "posix":
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    else:
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
                timeout=30,
            )
        process.kill()
    process.wait()


def run_once(argv: list[str], timeout: float) -> tuple[int | None, str]:
    """Run one command. The exit code is None when it hit the timeout."""
    # Windows starts `npm` only by its full name, npm.cmd.
    found = shutil.which(argv[0]) if sys.platform == "win32" else None
    # A file, not a pipe: a grandchild that keeps a pipe open would block the read.
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(
                [found or argv[0], *argv[1:]],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=os.name == "posix",
            )
        except (OSError, ValueError) as error:
            raise CannotStartError(f"cannot start {argv[0]!r}: {error}") from error
        code: int | None
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _stop(process)
            code = None
        except BaseException:
            _stop(process)
            raise
        return code, _read_output(output)


def _read_output(output: IO[bytes]) -> str:
    """Return the text, without the middle of a very large output."""
    size = output.seek(0, os.SEEK_END)
    output.seek(0)
    data = output.read(OUTPUT_HALF)
    if size > OUTPUT_HALF:
        output.seek(max(OUTPUT_HALF, size - OUTPUT_HALF))
        data += b"\n" + output.read()
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def tail(text: str) -> str:
    return "\n".join(text.splitlines()[-TAIL_LINES:])[-TAIL_CHARS:]
