#!/usr/bin/env python3
"""The lease on one consultation ledger, fenced at the ledger write (ADR-133).

A killed holder must not need a hand to clear its lock, so a lock nobody has
renewed for `LEASE_SECONDS` can be taken over. Expiry alone lets a paused
holder wake after a takeover and write anyway, so every ledger write goes
through `Lease.fenced`, which refuses unless the lock file still carries this
holder's token.

Checking a token and then writing is two steps, and a takeover can land between
them. Every step that reads or changes the lock file therefore runs under a
short operating-system lock on a sibling `.guard` file, and `fenced` keeps that
guard for the whole write. The system drops the guard when its process dies.
The guard file stays in place: removing it while a gate runs would let two
processes hold two different guards.

A token is compared for equality, not order. The check and the write are one
step under the guard, so the lock file is the current truth and there is no
older token for a resource to remember.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import errno
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Generator

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _controller_config import ControllerError
from controller_lock import exclusive

# A gate reads two small files and writes one, so a minute without a renewal is
# a dead or stopped process. Taking over too early costs that gate a refusal,
# never an uncharged consultation: the fence decides, not the clock.
LEASE_SECONDS = 60.0
# The guard is held for one small file operation, never for a whole gate.
GUARD_WAIT_SECONDS = 5.0
GUARD_POLL_SECONDS = 0.01
# Names no file. The guard's name is the held-out digest, and an interrupt can
# carry this message in its context past every scrubber.
_GUARD_BUSY = "another gate stopped inside a ledger write and still holds its guard"


class LeaseHeldError(Exception):
    """Another holder has a lease that has not expired."""

    def __init__(self) -> None:
        super().__init__(f"the lock was renewed within {LEASE_SECONDS:g} seconds")


class LeaseLostError(Exception):
    """The lock file no longer carries this holder's token."""

    def __init__(self) -> None:
        super().__init__("the lock no longer carries this holder's token")


class _Holder(NamedTuple):
    pid: int | None
    token: str | None


@contextlib.contextmanager
def _guard(lock: Path) -> Generator[None]:
    path = lock.with_suffix(".guard")
    deadline = time.monotonic() + GUARD_WAIT_SECONDS
    with contextlib.ExitStack() as stack:
        while True:
            try:
                stack.enter_context(exclusive(path, _GUARD_BUSY))
                break
            except ControllerError as exc:
                if str(exc) != _GUARD_BUSY:
                    raise OSError(errno.EIO, str(exc)) from None
            if time.monotonic() >= deadline:
                raise TimeoutError(errno.ETIMEDOUT, _GUARD_BUSY)
            time.sleep(GUARD_POLL_SECONDS)
        try:
            yield
        finally:
            # Nothing is written through the guard, so a failed close loses
            # nothing. Raising here would hide an answer already charged for.
            with contextlib.suppress(OSError):
                stack.close()


def _holder(lock: Path) -> _Holder:
    # A lock written before leases holds a bare pid, and a holder killed between
    # the create and the write leaves an empty file. Neither names a token, so
    # both are held until they expire, like any other lock.
    try:
        data = json.loads(lock.read_bytes())
    except (FileNotFoundError, ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        data = {}
    return _Holder(data.get("pid"), data.get("token"))


def _touch(lock: Path) -> None:
    now = time.time()
    os.utime(lock, (now, now))


def _idle_seconds(lock: Path) -> float | None:
    # Absolute, so a clock set back cannot leave a lock that expires in a year.
    try:
        return abs(time.time() - lock.lstat().st_mtime)
    except FileNotFoundError:
        return None


def _write_new(path: Path, flags: int, text: str) -> None:
    data = text.encode("utf-8")
    handle = os.open(path, os.O_CREAT | os.O_WRONLY | flags, 0o600)
    try:
        written = os.write(handle, data)
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(handle)
        raise
    # Not in a `finally`: a network filesystem can report a failed write here.
    os.close(handle)
    if written != len(data):
        raise OSError(errno.EIO, "short write")


def _record_takeover(lock: Path, idle: float, token: str) -> None:
    previous = _holder(lock)
    event = {
        "ts": dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds"),
        "idle_seconds": round(idle, 3),
        "previous_pid": previous.pid,
        "previous_token": previous.token,
        "pid": os.getpid(),
        "token": token,
    }
    records = lock.with_suffix(".takeovers.jsonl")
    # A full disk can cut a record short. The next one starts on its own line.
    cut_short = records.exists() and not records.read_bytes().endswith(b"\n")
    flags = os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    _write_new(records, flags, "\n" * cut_short + json.dumps(event) + "\n")


class Lease:
    """One holder's claim on a lock file. Build it with `acquire`."""

    def __init__(self, lock: Path, token: str) -> None:
        self._lock = lock
        self._token = token

    def _is_mine(self) -> bool:
        return _holder(self._lock).token == self._token

    @contextlib.contextmanager
    def fenced(self) -> Generator[None]:
        """Renew the lease, then run the body with no takeover possible.

        Yields:
            Nothing. The body holds the guard until it ends.

        Raises:
            LeaseLostError: Another holder took the lock, or a hand removed it.
        """
        with _guard(self._lock):
            if not self._is_mine():
                raise LeaseLostError
            _touch(self._lock)
            yield

    def release(self) -> None:
        """Remove the lock file, unless it now belongs to someone else."""
        with _guard(self._lock):
            if self._is_mine():
                self._lock.unlink(missing_ok=True)


def acquire(lock: Path) -> Lease:
    """Take the lease on `lock`, recording a takeover when one was needed.

    Returns:
        The lease, which every ledger write must go through.

    Raises:
        LeaseHeldError: A holder renewed the lock within `LEASE_SECONDS`.
        OSError: The guard stayed busy, or a lock or record write failed.
    """
    token = uuid.uuid4().hex
    with _guard(lock):
        idle = _idle_seconds(lock)
        if idle is not None:
            if idle <= LEASE_SECONDS:
                raise LeaseHeldError
            # Recorded first, so a takeover nobody can record does not happen.
            _record_takeover(lock, idle, token)
            lock.unlink()
        text = json.dumps({"pid": os.getpid(), "token": token})
        try:
            # Exclusive, so a gate from before leases still loses to this one.
            _write_new(lock, os.O_EXCL, text)
        except FileExistsError:
            raise LeaseHeldError from None
        except OSError:
            with contextlib.suppress(OSError):
                lock.unlink(missing_ok=True)
            raise
        _touch(lock)
    return Lease(lock, token)
