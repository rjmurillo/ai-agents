"""Defer cancellation signals while ``run(group=True)`` creates its child (ADR-127).

A grouped child runs in its own session, so a signal sent to the script never
reaches it; ``run`` must kill the child's process group when one arrives. A
handler that raises is unsafe while the child is being created: the exception
can leave ``Popen.__init__`` after the fork, or the gap between ``__enter__``
and the ``try`` that owns the cleanup, and the child would outlive the push
lock. It is also unsafe while the cleanup runs: a second signal that raised
before ``os.killpg`` would skip the kill (CWE-364).

``Cancellation`` has two modes:

* recording, from ``__enter__``: a handler records the first signal number and
  returns;
* raising, from ``arm(child)``, which ``run`` calls inside the cleanup scope. A
  handler first switches every handler back to recording, then kills the child's
  process group, then raises: KeyboardInterrupt for SIGINT, ``SystemExit(128 + n)``
  for the others. The child is dead before any exception exists, and a further
  signal is recorded, never raised. A signal recorded earlier takes the same path
  at once.

A signal the caller set to SIG_IGN stays ignored (``nohup``). ``__exit__``
restores every handler, then raises a signal recorded but never raised, so an
early return or a Popen failure cannot swallow it. When an exception is already
propagating, ``__exit__`` keeps it and drops the recorded signal. Handlers, not
a signal mask: a mask survives exec into the child, while a caught handler
resets to default.

``Capture`` and ``drain`` keep what a killed child had printed. That text stays out
of ``Completed``, so it cannot change how a caller classifies the failure.

Stdlib only, Python 3.10 floor. SIGHUP and SIGQUIT do not exist on Windows, so
they are looked up by name, and ``run`` builds a ``Cancellation`` only for a
grouped call, which is POSIX only.
"""

from __future__ import annotations

import contextlib
import os
import re
import signal
import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType, TracebackType
    from typing import Self

_CANCEL_SIGNALS = ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")
# Flags for a waitid that does not reap; 0 where waitid or WNOWAIT is absent.
_PEEK = (
    os.WEXITED | os.WNOHANG | os.WNOWAIT if hasattr(os, "waitid") and hasattr(os, "WNOWAIT") else 0
)


class Cancellation:
    """Context manager that makes a cancelling signal safe across child creation."""

    def __init__(self) -> None:
        # What ``signal.getsignal`` returns for each cancelling signal: the handlers to restore.
        self._saved: dict[
            int, Callable[[int, FrameType | None], None] | int | signal.Handlers | None
        ] = {}
        self._pending: int | None = None
        self._child: subprocess.Popen[str] | None = None

    def __enter__(self) -> Self:
        for name in _CANCEL_SIGNALS:
            signum = getattr(signal, name, None)
            if signum is None or signal.getsignal(signum) is signal.SIG_IGN:
                continue
            self._saved[signum] = signal.signal(signum, self._record)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        for signum, handler in self._saved.items():
            signal.signal(signum, handler if handler is not None else signal.SIG_DFL)
        if exc_type is None:
            self.raise_pending()

    def _record(self, signum: int, _frame: FrameType | None) -> None:
        if self._pending is not None:
            return
        self._pending = signum

    def defer(self) -> None:
        """Record, never raise, any further cancelling signal."""
        for signum in self._saved:
            signal.signal(signum, self._record)

    def arm(self, child: subprocess.Popen[str]) -> None:
        """Switch to raising mode for ``child``, then cancel on a signal recorded while recording."""
        self._child = child
        for signum in self._saved:
            signal.signal(signum, self._cancel)
        pending, self._pending = self._pending, None
        if pending is not None:
            self._cancel(pending, None)

    def _cancel(self, signum: int, _frame: FrameType | None) -> None:
        """Stop recording, kill a running child's group, then raise: no signal can skip the kill."""
        self.defer()
        child = self._child
        if child is not None and child.returncode is None:  # kill_child checks this again
            kill_child(child, self)
        _raise(signum)

    def raise_pending(self) -> None:
        """Raise the recorded signal once: KeyboardInterrupt for SIGINT, else SystemExit."""
        signum, self._pending = self._pending, None
        if signum is not None:
            _raise(signum)


def _raise(signum: int) -> None:
    if signum == signal.SIGINT:
        raise KeyboardInterrupt
    raise SystemExit(128 + signum)


def cancel_cause(exc: KeyboardInterrupt | SystemExit) -> str:
    """Name the cancel that ``_raise`` raised.

    Returns:
        ``interrupted`` or ``signal exit <code>``.
    """
    if isinstance(exc, KeyboardInterrupt):
        return "interrupted"
    return f"signal exit {exc.code}"


def _is_signalable(pid: object) -> bool:
    """True for a real int pid above 1: pid 1, 0, negatives and non-ints never take a signal.

    Returns:
        True when ``pid`` is an int above 1.
    """
    return type(pid) is int and pid > 1


def _refuse(child: subprocess.Popen[str], cancel: Cancellation | None) -> None:
    """Record the signal and say that no signal went out: not even ``child.kill()``."""
    if cancel is not None:
        cancel.defer()
    with contextlib.suppress(OSError):  # os.write is safe in a signal handler
        os.write(2, f"ship: refused to signal pid {child.pid!r}\n".encode())


def _group_of(child: subprocess.Popen[str]) -> int:
    """Return the group of ``child``; a zombie macOS hides from ``getpgid`` leads its own.

    Returns:
        The process group id of ``child``.

    Raises:
        ProcessLookupError: When the pid is gone and no zombie of this child holds it.
    """
    try:
        return os.getpgid(child.pid)
    except ProcessLookupError:
        if not _PEEK or os.waitid(os.P_PID, child.pid, _PEEK) is None:
            raise  # not this child, or no WNOWAIT: a plain waitid would reap it
        return child.pid


def kill_child(child: subprocess.Popen[str], cancel: Cancellation | None) -> None:
    """Kill ``child``; when ``cancel`` is set, record any signal first and kill the group it leads.

    The group kill runs only for an unreaped child that leads its own group, when that
    group is not the caller's (issue #7907). A reaped pid is free for reuse, and any
    other group holds processes this run did not start: a missed group kill is
    recoverable, a kill of the wrong group is not. An unreaped zombie keeps its pid, so
    its group is still safe. macOS hides a zombie from ``getpgid``, so a non-reaping
    ``waitid`` (Python 3.13 there) checks that the pid is still this child; while it
    holds the pid, a group with that id is one the child created. One window stays
    open: a signal after ``waitpid`` reaped the child and before ``Popen`` set
    ``returncode``.

    A pid that is not an int above 1 (a test double, pid 1, 0) takes no signal at all:
    ``kill(-1, SIGKILL)`` ends every process the user owns, and no real child has such a
    pid.

    A child that leads no group, or names the caller's group, is not a state ``run``
    can create, so that refusal writes a note to stderr after ``child.kill()``.
    """
    if not _is_signalable(child.pid):
        _refuse(child, cancel)
        return
    note = ""
    if cancel is not None:
        cancel.defer()
        with contextlib.suppress(OSError):  # ESRCH: gone; EPERM: only zombies left
            if child.returncode is None:
                own = os.getpgrp()
                pgid = _group_of(child)
                if _is_signalable(pgid) and pgid == child.pid != own:
                    os.killpg(pgid, signal.SIGKILL)
                else:
                    note = f"ship: skipped the group kill: pid {child.pid} pgid {pgid} "
                    note += f"own pgrp {own}\n"
    child.kill()
    if note:
        with contextlib.suppress(OSError):  # os.write is safe in a signal handler; print is not
            os.write(2, note.encode())
    if os.name == "nt":  # pragma: no cover - join the reader threads, as subprocess.run does
        child.communicate()


# A killed group closes its pipes at once. Only a process that left the group
# still holds one, so this bounds the wait for it.
DRAIN_SECONDS = 2.0

# Lines a helper prints after the real cause: they name the failure, not why.
_FOOTER_RE = re.compile(
    r"^(PR creation failed \(exit code|error: failed to push some refs|hint:|To \S)"
)


def cause_line(stderr: str, fallback: str) -> str:
    """The last stderr line that states a cause, skipping helper footer lines."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    causes = [line for line in lines if not _FOOTER_RE.match(line)]
    return (causes or lines or [fallback])[-1]


class Capture:
    """The output and outcome of one child; ``kept`` stays False when no child ran."""

    __slots__ = ("kept", "outcome", "stderr", "stdout")

    def __init__(self) -> None:
        self.kept = False
        self.outcome = ""
        self.stdout = ""
        self.stderr = ""

    def keep(self, outcome: str, stdout: str | bytes | None, stderr: str | bytes | None) -> None:
        """Record what the child printed, replacing any earlier record."""
        self.kept = True
        self.outcome = outcome
        self.stdout = _text(stdout)
        self.stderr = _text(stderr)


def _text(output: str | bytes | None) -> str:
    """Normalize output: ``TimeoutExpired`` holds bytes or None even for a text-mode child.

    Returns:
        The output as text with ``\\n`` line ends.
    """
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    return (output or "").replace("\r\n", "\n")


def drain(child: subprocess.Popen[str], capture: Capture | None, outcome: str) -> None:
    """Keep what the killed ``child`` printed. Never raises, so the caller's result stands.

    A second ``communicate`` returns the output the first one had read. After a signal
    this is best effort: a chunk read at that instant can be lost.
    """
    if capture is None:
        return
    try:
        out, err = child.communicate(timeout=DRAIN_SECONDS)
    except subprocess.TimeoutExpired as exc:
        capture.keep(outcome, exc.stdout, exc.stderr)
    except (OSError, ValueError, KeyboardInterrupt):
        capture.keep(outcome, None, None)
    else:
        capture.keep(outcome, out, err)
