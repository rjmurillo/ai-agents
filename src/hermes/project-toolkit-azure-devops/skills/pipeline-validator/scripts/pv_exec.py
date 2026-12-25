"""Child-process runner for the pipeline-validator scripts (ADR-127 decision 3).

Every call passes its argument list to the program directly; no shell reads
it. One script run is one agent tool call, which the host stops at 600
seconds, so all children share ``RUN_BUDGET_SECONDS`` and the script always
gets to print its terminal line.

Windows: ``az`` is a batch file, and cmd.exe re-parses the arguments of a batch
file. So ``windows_command`` calls the Python that ships beside it, and refuses
an ``az`` without one. It looks a program up on absolute ``PATH`` entries only,
so a checked-in ``az.cmd`` cannot stand in for the CLI.

Stdlib only, Python 3.10 floor.
"""

from __future__ import annotations

import asyncio
import os
import signal
import time
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple

RUN_BUDGET_SECONDS = 540
COMMAND_TIMEOUT_SECONDS = 120
KILL_WAIT_SECONDS = 5
TIMEOUT_CODE = 124
REFUSED_CODE = 126
MISSING_CODE = 127
# Variables that would point a child at another repository than the checkout.
CHILD_ENV_DROP = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
    }
)
BATCH_SUFFIXES = (".cmd", ".bat")


class Outcome(NamedTuple):
    """What one command returned."""

    code: int
    stdout: str
    stderr: str


class Budget:
    """The seconds that all children of this script run share."""

    deadline = time.monotonic() + RUN_BUDGET_SECONDS

    @classmethod
    def remaining(cls) -> float:
        """Return the seconds left, or zero once they are spent.

        Returns:
            Zero or more seconds.
        """
        return max(0.0, cls.deadline - time.monotonic())


def on_windows() -> bool:
    """Tell whether this host is Windows; one seam for callers and tests.

    Returns:
        True on Windows.
    """
    return os.name == "nt"


def find_program(name: str) -> Path:
    """Look ``name`` up on the absolute ``PATH`` entries, never in the checkout.

    Returns:
        The path of the program.

    Raises:
        FileNotFoundError: The program is on no absolute ``PATH`` entry.
    """
    suffixes = [s for s in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if s]
    folders = [Path(entry) for entry in os.environ.get("PATH", "").split(os.pathsep)]
    for folder in folders:
        for suffix in suffixes:
            candidate = folder / f"{name}{suffix}"
            if folder.is_absolute() and candidate.is_file():
                return candidate
    raise FileNotFoundError(name)


def windows_command(argv: list[str]) -> list[str]:
    """Build the Windows argument list for ``argv``.

    Returns:
        The program path or its bundled Python, then the arguments.

    Raises:
        FileNotFoundError: The program is missing, or is a batch file with no Python beside it.
    """
    found = find_program(argv[0])
    if found.suffix.lower() not in BATCH_SUFFIXES:
        return [str(found), *argv[1:]]
    # The installer puts python.exe above az.cmd. A virtual environment puts it beside az.bat.
    folder = found.resolve().parent
    for python in (folder.parent / "python.exe", folder / "python.exe"):
        if argv[0] == "az" and python.is_file():
            return [str(python), "-IBm", "azure.cli", *argv[1:]]
    message = f"{found} has no Python beside it"
    raise FileNotFoundError(message)


def stop_process(proc: asyncio.subprocess.Process) -> None:
    """Stop the child and, on POSIX, everything it started."""
    with suppress(ProcessLookupError, PermissionError):
        if on_windows():
            proc.kill()
        else:
            os.killpg(proc.pid, signal.SIGKILL)


async def run_child(command: list[str], cwd: Path, env: dict[str, str], limit: float) -> Outcome:
    """Run ``command`` and wait at most ``limit`` seconds for it.

    Returns:
        Its exit code and output, or ``TIMEOUT_CODE``.
    """
    pipe = asyncio.subprocess.PIPE
    proc = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=pipe,
        stderr=pipe,
        cwd=cwd,
        env=env,
        start_new_session=not on_windows(),
    )
    talk = asyncio.ensure_future(proc.communicate())
    await asyncio.wait({talk}, timeout=limit)
    if not talk.done():
        stop_process(proc)
        # A grandchild on Windows can hold the pipes open, so this wait has a limit too.
        await asyncio.wait({talk}, timeout=KILL_WAIT_SECONDS)
        talk.cancel()
        return Outcome(TIMEOUT_CODE, "", f"{command[0]}: timed out after {limit:.0f}s")
    texts = [part.decode("utf-8", "replace").replace("\r\n", "\n") for part in talk.result()]
    return Outcome(proc.returncode or 0, *texts)


def run(argv: list[str], cwd: Path, timeout: float = COMMAND_TIMEOUT_SECONDS) -> Outcome:
    """Run ``argv`` with no shell. A missing program or a timeout is reported, not raised.

    Returns:
        What the command returned, or one of the three ``*_CODE`` values with a reason.
    """
    limit = min(timeout, Budget.remaining())
    if limit <= 0:
        return Outcome(TIMEOUT_CODE, "", f"{argv[0]}: no time left in this call")
    env = {key: value for key, value in os.environ.items() if key not in CHILD_ENV_DROP}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        command = windows_command(argv) if on_windows() else argv
        return asyncio.run(run_child(command, cwd, env, limit))
    except FileNotFoundError as exc:
        return Outcome(MISSING_CODE, "", f"{argv[0]}: not found ({exc})")
    except OSError as exc:
        return Outcome(REFUSED_CODE, "", f"{argv[0]}: {exc.strerror}")
