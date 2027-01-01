"""Run one heavy command at a time on this host, and start it when the host is calm.

Worker lanes share one computer. A full gate or a push that starts on a loaded host can
pass its time limit and fail. This command takes the lock that all lanes share, waits for
a low load while it holds the lock, and then runs the command.

It reads the load only. Do not count processes such as ``pre_pr.py`` to find a calm host:
``pgrep -f`` also matches a job that only waits for this lock, so the count stays above
zero for as long as a queue exists. Do not wait for a low load before the lock either: a
lane that waits outside the queue has no place in it.

The load wait has a limit. At the limit the command starts at any load, because the lanes
behind it wait too. Put a time limit for the command itself inside the turn, after ``--``:

    python3 scripts/factory/heavy_turn.py -- timeout -k 30 3600 uv run pytest tests/factory

This program takes the lock itself. Do not put ``flock`` on the same file around it: the
two then wait for each other with no end.

The command gets the lock file too, as with ``flock``, and each open file that this program
got from its caller, such as the second lock of a loop job. If a signal stops this program,
those locks stay taken until the command ends.

EXIT CODES (ADR-035):
    The exit code of the command, or 128 plus the signal that stopped it.
    2: wrong arguments, a command or a lock file that cannot be used, or a host without
       POSIX file locks.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

if sys.platform != "win32":
    import fcntl

LOCK = Path.home() / ".cache/ai-agents/factory-heavy-turn.lock"
# Lanes of this factory hold a push until the load is under this value. It is an absolute load,
# chosen for the factory host with 8 CPUs. ``host_headroom`` reads CPU pressure and runnable tasks
# first, so do not compare its limit with this one. Use ``--max-load`` on a host of another size.
MAX_LOAD = 14.0
LOAD_WAIT_SECONDS = 300.0
POLL_SECONDS = 5.0
EXIT_CONFIG = 2
SIGNAL_BASE = 128


def _say(text: str) -> None:
    line = f"heavy_turn: {time.strftime('%H:%M:%S')} {text}\n"
    # A log that takes no text must not stop the command or change its exit code. The write has
    # no buffer, so a lost line leaves nothing behind, and the command keeps its own stderr.
    with suppress(OSError):
        os.write(2, line.encode())


def one_minute_load() -> float:
    """Read the load average of the last minute.

    Returns:
        The load average.
    """
    return os.getloadavg()[0]


def wait_for_calm(
    max_load: float,
    limit: float,
    *,
    load: Callable[[], float] = one_minute_load,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> float:
    """Wait until the load is under ``max_load``, for at most ``limit`` seconds.

    Returns:
        The last load that it read. It is ``max_load`` or more when the limit ended the wait.
    """
    end = clock() + limit
    while (now := load()) >= max_load:
        left = end - clock()
        if left <= 0:
            break
        sleep(min(POLL_SECONDS, left))
    return now


def run_turn(command: Sequence[str], lock: Path, max_load: float, load_wait: float) -> int:
    """Take the lock, wait for a calm host, and run the command.

    Returns:
        The exit code of the command, or 128 plus the signal that stopped it.
    """
    lock.parent.mkdir(parents=True, exist_ok=True)
    # A sandbox can mount the lock read-only. A lock needs no write access, as with ``flock``.
    with os.fdopen(os.open(lock, os.O_RDONLY | os.O_CREAT, 0o600)) as held:
        _say("waiting for the turn")
        fcntl.flock(held, fcntl.LOCK_EX)
        _say(f"got the turn, waits at most {load_wait:g} s for a load under {max_load:g}")
        load = wait_for_calm(max_load, load_wait)
        state = "calm" if load < max_load else f"still loaded after {load_wait:g} s"
        _say(f"start, load {load:.1f} ({state})")
        fcntl.fcntl(held, fcntl.F_SETFD, 0)  # Without the close flag, the command gets it too.
        # A caller that ignores this signal would hide the exit code from ``waitpid``.
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
        # Python ignores these two signals, and a new program would keep that.
        usual = (signal.SIGPIPE, signal.SIGXFSZ)
        child = os.posix_spawnp(command[0], [*command], os.environ, setsigdef=usual)
        code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
        code = code if code >= 0 else SIGNAL_BASE - code
        _say(f"end, exit {code}")
    return code


def _number(text: str) -> float:
    with suppress(ValueError):
        if 0 <= (value := float(text)) < float("inf"):
            return value
    message = f"{text!r} is not a number of zero or more"
    raise argparse.ArgumentTypeError(message)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Returns:
        The exit code, as the module docstring describes it.
    """
    parser = argparse.ArgumentParser(description="Run one heavy command at a time on this host.")
    parser.add_argument("--lock", type=Path, default=LOCK, help="the lock file that lanes share")
    parser.add_argument(
        "--max-load", type=_number, default=MAX_LOAD, help="start under this one-minute load"
    )
    parser.add_argument(
        "--load-wait",
        type=_number,
        default=LOAD_WAIT_SECONDS,
        help="seconds to wait for that load, after the lock",
    )
    parser.add_argument("command", nargs="+", help="the command, after --")
    args = parser.parse_args(argv)
    if not args.command[0]:
        parser.error("the command is empty")
    if sys.platform == "win32":
        _say("needs a POSIX host")
        return EXIT_CONFIG
    try:
        return run_turn(args.command, args.lock, args.max_load, args.load_wait)
    except OSError as error:
        _say(f"cannot start: {error}")
        return EXIT_CONFIG


if __name__ == "__main__":
    raise SystemExit(main())
