"""Helpers that run the forge server of a sandbox for a test. No jail, no model."""

from __future__ import annotations

import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_forge_server
from evals.workflow_value.forge import gh_client
from evals.workflow_value.forge.runner import run_command

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from evals.workflow_value.forge.runner import CommandResult


WAIT = 10.0


def wait_for(condition: Callable[[], bool], what: str) -> None:
    """Poll `condition` for `WAIT` seconds, and fail with `what` when it stays false.

    Raises:
        AssertionError: When `condition` is still false after `WAIT` seconds.
    """
    deadline = time.monotonic() + WAIT
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    if not condition():
        raise AssertionError(what)


def gone(pid: int) -> bool:
    """Tell whether process `pid` ended. A zombie that its parent has not reaped counts.

    Returns:
        True when the process is gone or is a zombie.
    """
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
    except OSError:
        return True
    return state == "Z"


@contextmanager
def forge_env(root: Path, binds: list[Path] | None = None) -> Generator[dict[str, str], None, None]:
    """Serve the forge of the sandbox `root` and yield the environment of a client.

    Yields:
        The environment that points `bin/gh` at the socket of the server.
    """
    plan = wv_forge_server.plan(root, sys.executable, binds or [])
    with wv_forge_server.serve(plan):
        yield {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(root),
            gh_client.SOCKET_ENV: str(plan.folder / wv_forge_server.SOCKET_NAME),
        }


def gh(root: Path, env: dict[str, str], *argv: str, cwd: Path, stdin: str = "") -> CommandResult:
    """Run the `gh` client of the sandbox `root` with `argv`.

    Returns:
        The finished process.
    """
    return run_command(
        [str(root / "bin" / "gh"), *argv], cwd=cwd, env=env, timeout=120, stdin_text=stdin
    )


# A check command that reports what a jailed check can do. It prints one JSON object.
CHECK_PROBE = """
import os, socket, sys
out = {}
def tried(name, fn):
    try:
        fn(); out[name] = "ok"
    except OSError as exc:
        out[name] = type(exc).__name__
tried("write_here", lambda: open("here.txt", "w").close())
tried("write_etc", lambda: open("/etc/wv-probe", "w").close())
tried("write_usr", lambda: open("/usr/wv-probe", "w").close())
tried("write_state", lambda: open(sys.argv[2], "w").close())
tried("connect", lambda: socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=2))
tried("resolve", lambda: socket.getaddrinfo("example.com", 80))
import json; print(json.dumps(out))
"""
