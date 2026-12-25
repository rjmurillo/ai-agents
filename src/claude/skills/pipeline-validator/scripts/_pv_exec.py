"""Child-process runner for the pipeline-validator scripts (ADR-127 decision 3).

Every call builds its argument list in code and runs without a shell. One
script run is one agent tool call, which the host stops at 600 seconds, so
all children share ``RUN_BUDGET_SECONDS`` and the script always gets to print
its terminal line.

Windows: ``az`` is ``az.cmd``, which CreateProcess does not find from a bare
name, and cmd.exe re-parses its arguments. ``windows_command`` looks a program
up on absolute ``PATH`` entries only, so a checked-in ``az.cmd`` cannot stand
in for the CLI. It calls the Python that ships beside ``az.cmd`` when there is
one, and otherwise refuses an argument that cmd.exe would rewrite.

Stdlib only, Python 3.10 floor.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

RUN_BUDGET_SECONDS = 540
COMMAND_TIMEOUT_SECONDS = 120
_DEADLINE = time.monotonic() + RUN_BUDGET_SECONDS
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
_BATCH_SUFFIXES = (".cmd", ".bat")
_BATCH_UNSAFE = re.compile(r'[%!"\r\n]|\\\Z')


@dataclass(frozen=True)
class Outcome:
    """What one command returned."""

    code: int
    stdout: str
    stderr: str


def remaining_seconds() -> float:
    """Seconds left in this run's shared budget, or zero once it is spent."""
    return max(0.0, _DEADLINE - time.monotonic())


def on_windows() -> bool:
    """Return whether this host is Windows; one seam for callers and tests."""
    return os.name == "nt"


def _find_program(name: str) -> str | None:
    suffixes = [s for s in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if s]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isabs(entry):
            continue
        for suffix in suffixes:
            candidate = os.path.join(entry, name + suffix)
            if os.path.isfile(candidate):
                return candidate
    return None


def windows_command(argv: list[str]) -> list[str] | str | None:
    """Return the command line for ``argv`` on Windows, or None when it is unsafe.

    Raises:
        FileNotFoundError: The program is on no absolute ``PATH`` entry.
    """
    found = _find_program(argv[0])
    if found is None:
        raise FileNotFoundError(argv[0])
    if not found.lower().endswith(_BATCH_SUFFIXES):
        return [found, *argv[1:]]
    bundled = Path(found).resolve().parent.parent / "python.exe"
    if argv[0] == "az" and bundled.is_file():
        return [str(bundled), "-IBm", "azure.cli", *argv[1:]]
    if any(_BATCH_UNSAFE.search(arg) for arg in argv[1:]):
        return None
    return " ".join(f'"{part}"' for part in [found, *argv[1:]])


def _kill(proc: subprocess.Popen[str]) -> None:
    """Stop the child and, on POSIX, everything it started."""
    if on_windows():
        proc.kill()
    else:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
    with suppress(subprocess.TimeoutExpired):
        proc.communicate(timeout=5)


def run(argv: list[str], cwd: Path, timeout: float = COMMAND_TIMEOUT_SECONDS) -> Outcome:
    """Run ``argv`` with no shell. A missing program or a timeout is reported, not raised."""
    timeout = min(timeout, remaining_seconds())
    if timeout <= 0:
        return Outcome(TIMEOUT_CODE, "", f"{argv[0]}: no time left in this call")
    env = {key: value for key, value in os.environ.items() if key not in CHILD_ENV_DROP}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        command = windows_command(argv) if on_windows() else argv
        if command is None:
            return Outcome(REFUSED_CODE, "", f"{argv[0]}: cmd.exe would rewrite an argument")
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
            env=env,
            start_new_session=not on_windows(),
        )
    except FileNotFoundError:
        return Outcome(MISSING_CODE, "", f"{argv[0]}: not found")
    except OSError as exc:
        return Outcome(REFUSED_CODE, "", f"{argv[0]}: {exc.strerror}")
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(proc)
        return Outcome(TIMEOUT_CODE, "", f"{argv[0]}: timed out after {timeout:.0f}s")
    return Outcome(proc.returncode, out, err)
