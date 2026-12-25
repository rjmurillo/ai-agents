"""Tests for scripts/eval/ledger_lease.py, the fenced ledger lease (ADR-133).

`test_ledger_lock_faults.py` holds the end-to-end fault scenarios. This file
covers the branches those cannot reach, and the errors a stuck guard causes.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import sys
import time
import traceback
from typing import TYPE_CHECKING, NoReturn

import pytest

from tests.eval.ledger_lock_support import (
    Bench,
    call,
    expect,
    expect_equal,
    make_bench,
    once_before,
    revealed,
)

if TYPE_CHECKING:
    from pathlib import Path

# The optimizer loads the lease, so this is the module the gate really uses.
lease_module = sys.modules["ledger_lease"]
lock_module = sys.modules["controller_lock"]
LEASE = lease_module.LEASE_SECONDS
_FULL = OSError(errno.ENOSPC, "No space left on device")


@pytest.fixture
def lock(tmp_path: Path) -> Path:
    return tmp_path / "group.lock"


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    return make_bench(tmp_path, monkeypatch)


def _age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


def _records(lock: Path) -> list[dict[str, str | int | float | None]]:
    text = lock.with_suffix(".takeovers.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _expect_renewed(lock: Path) -> None:
    expect("the lease was not renewed", ok=time.time() - lock.stat().st_mtime < LEASE / 4)


def _full_disk(*_args: int | bytes) -> NoReturn:
    raise _FULL


def _interrupt(_seconds: float) -> NoReturn:
    raise KeyboardInterrupt


def test_acquire_and_release_leave_no_lock_and_no_record(lock: Path) -> None:
    lease = lease_module.acquire(lock)
    expect_equal(json.loads(lock.read_text(encoding="utf-8"))["pid"], os.getpid())
    lease.release()
    expect_equal([path.name for path in lock.parent.iterdir()], ["group.guard"])


def test_a_live_lease_refuses_a_second_holder(lock: Path) -> None:
    lease_module.acquire(lock)
    _age(lock, LEASE / 2)
    with pytest.raises(lease_module.LeaseHeldError):
        lease_module.acquire(lock)


def test_the_record_names_both_sides_of_a_takeover(lock: Path) -> None:
    lease_module.acquire(lock)
    old = json.loads(lock.read_text(encoding="utf-8"))
    _age(lock, LEASE * 2)
    lease_module.acquire(lock)
    new = json.loads(lock.read_text(encoding="utf-8"))
    (record,) = _records(lock)
    expect_equal((record["previous_pid"], record["previous_token"]), (old["pid"], old["token"]))
    expect_equal((record["pid"], record["token"]), (new["pid"], new["token"]))
    expect("a takeover reused the token", ok=old["token"] != new["token"])
    expect(str(record), ok=float(record["idle_seconds"] or 0) > LEASE)


@pytest.mark.parametrize("content", ["", "999", "{", "[]", "[" * 200_000])
def test_a_lock_that_names_no_holder_is_held_until_it_expires(lock: Path, content: str) -> None:
    """A bare pid is what the lock before leases wrote; empty is a killed create."""
    lock.write_text(content, encoding="utf-8")
    with pytest.raises(lease_module.LeaseHeldError):
        lease_module.acquire(lock)
    _age(lock, LEASE * 2)
    lease_module.acquire(lock)
    expect_equal(_records(lock)[0]["previous_token"], None)


def test_a_clock_set_back_does_not_hold_the_lock_for_a_year(lock: Path) -> None:
    lease_module.acquire(lock)
    _age(lock, -365 * 86400.0)
    lease_module.acquire(lock)
    expect_equal(len(_records(lock)), 1)


@pytest.mark.parametrize("idle", [LEASE / 2, LEASE * 2])
def test_a_fenced_write_renews_a_lease_nobody_took(lock: Path, idle: float) -> None:
    lease = lease_module.acquire(lock)
    _age(lock, idle)
    with lease.fenced():
        _expect_renewed(lock)


@pytest.mark.parametrize("taker", ["still holds it", "came and went"])
def test_a_lost_lease_never_reaches_the_write(lock: Path, taker: str) -> None:
    sleeper = lease_module.acquire(lock)
    _age(lock, LEASE * 2)
    winner = lease_module.acquire(lock)
    if taker == "came and went":
        winner.release()
    with pytest.raises(lease_module.LeaseLostError), sleeper.fenced():
        pytest.fail("the fenced body ran")


def test_no_takeover_can_land_inside_a_fenced_write(
    lock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check and the write are one step, however long the write takes."""
    monkeypatch.setattr(lease_module, "GUARD_WAIT_SECONDS", 0.05)
    lease = lease_module.acquire(lock)
    with lease.fenced():
        _age(lock, LEASE * 2)
        with pytest.raises(TimeoutError, match="still holds its guard"):
            lease_module.acquire(lock)
    expect("a takeover landed", ok=not lock.with_suffix(".takeovers.jsonl").exists())


def test_a_waiter_gets_the_guard_once_it_is_free(
    lock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []

    def hold():
        with lock_module.exclusive(lock.with_suffix(".guard"), "busy"):
            yield

    def freed(seconds: float) -> None:
        waits.append(seconds)
        holder.close()

    holder = hold()
    next(holder)
    monkeypatch.setattr(lease_module.time, "sleep", freed)
    lease_module.acquire(lock)
    expect_equal((lock.exists(), len(waits)), (True, 1))


def test_a_create_that_loses_to_an_older_gate_reports_a_holder(
    lock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A gate from before leases takes no guard, so it can land in between."""

    def lands_in_between(path: Path) -> None:
        path.write_text("999", encoding="utf-8")

    monkeypatch.setattr(lease_module, "_idle_seconds", lands_in_between)
    with pytest.raises(lease_module.LeaseHeldError):
        lease_module.acquire(lock)
    expect_equal(lock.read_text(encoding="utf-8"), "999")


def test_a_failed_create_leaves_no_lock(lock: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lease_module.os, "write", _full_disk)
    with pytest.raises(OSError, match="No space left"):
        lease_module.acquire(lock)
    expect("a failed create left a lock", ok=not lock.exists())


@pytest.mark.parametrize(
    ("write", "why"),
    [(_full_disk, "No space left"), (lambda _handle, data: len(data) - 1, "short write")],
)
def test_a_takeover_that_cannot_be_recorded_does_not_happen(
    lock: Path, monkeypatch: pytest.MonkeyPatch, write, why: str
) -> None:
    lease_module.acquire(lock)
    before = lock.read_bytes()
    _age(lock, LEASE * 2)
    monkeypatch.setattr(lease_module.os, "write", write)
    with pytest.raises(OSError, match=why):
        lease_module.acquire(lock)
    expect_equal(lock.read_bytes(), before)


def test_a_record_cut_short_does_not_spoil_the_next_one(
    lock: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.write
    lease_module.acquire(lock)
    _age(lock, LEASE * 2)
    with monkeypatch.context() as patch:
        patch.setattr(lease_module.os, "write", lambda handle, data: real(handle, data[:9]))
        with pytest.raises(OSError, match="short write"):
            lease_module.acquire(lock)
    lease_module.acquire(lock)
    token = json.loads(lock.read_text(encoding="utf-8"))["token"]
    cut, whole = lock.with_suffix(".takeovers.jsonl").read_text(encoding="utf-8").splitlines()
    expect_equal((len(cut), json.loads(whole)["token"]), (9, token))


class _StuckGuard:
    """Another gate, stopped inside a guarded step until the test ends."""

    def __init__(self, bench: Bench) -> None:
        self.path = bench.lock.with_suffix(".guard")
        self._held = self._hold()

    def _hold(self):
        with lock_module.exclusive(self.path, "stuck"):
            yield

    def stick(self) -> None:
        next(self._held)

    def free(self) -> None:
        self._held.close()


@pytest.fixture
def stuck(bench: Bench, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(lease_module, "GUARD_WAIT_SECONDS", 0.05)
    guard = _StuckGuard(bench)
    yield guard
    guard.free()


def test_a_guard_stuck_at_the_charge_spends_nothing(
    bench: Bench, stuck: _StuckGuard, monkeypatch: pytest.MonkeyPatch
) -> None:
    once_before(monkeypatch, "_read_results", stuck.stick)
    code, document = call(bench.gate())
    expect_equal((code, document["type"], bench.spent()), (2, "ConfigError", 0))
    expect("the error names the digest", ok=bench.key not in str(document))


def test_a_guard_stuck_at_the_release_keeps_the_answer(
    bench: Bench,
    stuck: _StuckGuard,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    once_before(monkeypatch, "_covers_holdout", stuck.stick)
    _, document = call(bench.gate())
    warning = capsys.readouterr().err
    expect_equal((document["compared"], bench.spent()), (True, 1))
    expect(warning, ok="could not remove the lock" in warning)
    expect("the warning names the digest", ok=bench.key not in warning)


def test_a_guard_that_cannot_be_opened_is_reported_without_the_digest(bench: Bench) -> None:
    bench.lock.with_suffix(".guard").mkdir()
    code, document = call(bench.gate())
    expect_equal((code, document["type"], bench.spent()), (2, "ConfigError", 0))
    expect("the error names the digest", ok=bench.key not in str(document))


def test_an_interrupted_release_does_not_print_the_digest(
    bench: Bench, stuck: _StuckGuard, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An interrupt escapes every scrubber and brings the first error along."""
    refusals = [lock_module.ControllerError(f"could not lock {stuck.path}")]
    real = lock_module.exclusive

    def refuse_once(path: Path, busy: str):
        if refusals:
            raise refusals.pop()
        return real(path, busy)

    def stick() -> None:
        stuck.stick()
        monkeypatch.setattr(lease_module, "exclusive", refuse_once)

    once_before(monkeypatch, "_read_results", stick)
    monkeypatch.setattr(lease_module.time, "sleep", _interrupt)
    with pytest.raises(KeyboardInterrupt) as caught:
        call(bench.gate())
    printed = "".join(traceback.format_exception(caught.value))
    expect("the traceback names the digest", ok=bench.key not in printed)


@pytest.fixture
def unclosable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every guard is dropped, and every close then reports a failure."""
    real = lock_module.exclusive

    @contextlib.contextmanager
    def exclusive(path: Path, busy: str):
        try:
            with real(path, busy):
                yield
        finally:
            raise OSError(errno.EIO, "Input/output error", str(path))

    monkeypatch.setattr(lease_module, "exclusive", exclusive)


@pytest.mark.usefixtures("unclosable")
def test_a_guard_that_fails_to_close_keeps_the_answers_it_charged_for(bench: Bench) -> None:
    outcomes = [call(bench.gate()), call(bench.report())]
    expect_equal((revealed(outcomes), bench.spent(), bench.reports_spent()), (2, 1, 1))
    expect("a finished gate left its lock", ok=not bench.lock.exists())


@pytest.mark.usefixtures("unclosable")
def test_a_guard_that_fails_to_close_does_not_hide_a_failed_write(lock: Path) -> None:
    lease = lease_module.acquire(lock)
    with pytest.raises(OSError, match="No space left"), lease.fenced():
        _full_disk()
