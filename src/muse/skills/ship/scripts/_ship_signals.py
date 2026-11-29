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

Stdlib only, Python 3.10 floor. SIGHUP and SIGQUIT do not exist on Windows, so
they are looked up by name, and ``run`` builds a ``Cancellation`` only for a
grouped call, which is POSIX only.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
from types import FrameType, TracebackType
from typing import Any

_CANCEL_SIGNALS = ("SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT")


class Cancellation:
    """Context manager that makes a cancelling signal safe across child creation."""

    def __init__(self) -> None:
        self._saved: dict[int, Any] = {}
        self._pending: int | None = None
        self._child: subprocess.Popen[str] | None = None

    def __enter__(self) -> Cancellation:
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
            signal.signal(signum, signal.SIG_DFL if handler is None else handler)
        if exc_type is None:
            self.raise_pending()

    def _record(self, signum: int, _frame: FrameType | None) -> None:
        if self._pending is None:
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


def kill_child(child: subprocess.Popen[str], cancel: Cancellation | None) -> None:
    """Kill ``child``; when ``cancel`` is set, record any signal first and kill the group it leads.

    The group kill runs only when ``_own_child_group`` names a safe group. Otherwise
    only ``child.kill()`` runs, and a hook left in a group whose leader was reaped
    lives on: a missed group kill is recoverable, a kill of the wrong group is not.
    A refusal note goes to stderr after ``child.kill()``, so a stalled stderr pipe
    cannot delay the kill.
    """
    note = ""
    if cancel is not None:
        cancel.defer()
        pgid, note = _own_child_group(child)
        if pgid is not None:
            with contextlib.suppress(OSError):  # ESRCH: gone; EPERM: only zombies left
                os.killpg(pgid, signal.SIGKILL)
    child.kill()
    if note:
        with contextlib.suppress(OSError):  # os.write is safe in a signal handler; print is not
            os.write(2, note.encode())
    if os.name == "nt":  # pragma: no cover - join the reader threads, as subprocess.run does
        child.communicate()


def _own_child_group(child: subprocess.Popen[str]) -> tuple[int | None, str]:
    """Return the group ``child`` leads, or None when a group kill is unsafe, plus a note.

    A reaped child's pid is free, so the kernel can give it to an unrelated process
    that leads its own group. A child that never called setsid shares a group with
    someone else. The caller's own group can hold the agent session. In each case the
    group is not one this process started, and only ``child.kill()`` runs (issue #7907).
    An exited child that ``Popen`` did not reap yet is a zombie that keeps its pid,
    so its group is still safe to kill.

    One narrow window stays open: a signal that lands after ``waitpid`` reaped the
    child and before ``Popen`` set ``returncode``. Then ``getpgid`` sees a free pid,
    which names a group only if the kernel gave it to a new group leader within
    that window. ``getpgid`` alone cannot close it.

    A child that leads no group, or that names the caller's own group, is not a
    state ``run`` can create, so that refusal returns a note for stderr. The other
    refusals are expected and return an empty note.
    """
    if child.returncode is not None:
        return None, ""
    try:
        pgid = os.getpgid(child.pid)
    except OSError:
        return None, ""
    caller_pgrp = os.getpgrp()
    if pgid != child.pid or pgid == caller_pgrp:
        return None, (
            f"ship: skipped the group kill: pid {child.pid} pgid {pgid} own pgrp {caller_pgrp}\n"
        )
    return pgid, ""
