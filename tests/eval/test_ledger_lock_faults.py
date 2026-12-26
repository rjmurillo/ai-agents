"""Fault scenarios for the consultation ledger lock (ADR-133, issue #7688).

Each scenario drives the real command against a killed, paused, or racing
holder, and checks only what a caller can see: exit codes, the decision
document, and the ledger. None of them names the lease module, so the file also
runs against the lock it replaced and scores it.

A paused process is simulated by aging the lock file and running the second
command from inside the first one's read of its results. That is the point where
the first command has read the ledger and has not yet charged it.
"""

from __future__ import annotations

import contextvars
from typing import TYPE_CHECKING

import pytest

from tests.eval.ledger_lock_support import (
    CAP,
    DAY,
    Bench,
    Outcome,
    call,
    expect,
    expect_equal,
    internals,
    make_bench,
    once_before,
    revealed,
)

if TYPE_CHECKING:
    from pathlib import Path

_REFUSED = 2
_RACERS = 6
# Under one lease, over half of one: two of these outlast a lease.
_STALL = 40.0


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    return make_bench(tmp_path, monkeypatch)


def _expect_contention(outcome: Outcome) -> None:
    code, document = outcome
    expect_equal(code, _REFUSED)
    expect(str(document), ok="another gate holds" in str(document.get("error")))


def test_a_killed_holder_does_not_need_a_hand_to_clear_it(bench: Bench) -> None:
    bench.kill_a_gate()
    bench.age(DAY)
    outcome = call(bench.gate())
    expect(str(outcome), ok=revealed([outcome]) == 1)
    expect_equal(bench.spent(), 1)


def test_a_takeover_leaves_a_record(bench: Bench) -> None:
    bench.kill_a_gate()
    bench.age(DAY)
    call(bench.gate())
    records = [path.read_text(encoding="utf-8") for path in bench.ledgers.glob("*takeover*")]
    expect("no takeover record", ok=any(record.strip() for record in records))


def test_a_paused_gate_cannot_charge_after_a_takeover(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes: list[Outcome] = []

    def overtake() -> None:
        bench.age(DAY)
        outcomes.append(call(bench.gate()))

    once_before(monkeypatch, "_read_results", overtake)
    code, sleeper = call(bench.gate())
    expect_equal(revealed(outcomes), 1)
    expect_equal((code, sleeper.get("type")), (_REFUSED, "ConfigError"))
    expect_equal(bench.spent(), 1)


def test_a_hand_cleared_lock_does_not_buy_a_free_consultation(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes: list[Outcome] = []

    def clear_and_overtake() -> None:
        bench.lock.unlink()
        outcomes.append(call(bench.gate()))

    once_before(monkeypatch, "_read_results", clear_and_overtake)
    outcomes.append(call(bench.gate()))
    expect_equal(revealed(outcomes), bench.spent())


def test_a_hand_cleared_lock_does_not_reveal_the_test_group_twice(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes: list[Outcome] = []

    def clear_and_overtake() -> None:
        (bench.ledgers / f"{bench.report_key}.lock").unlink()
        outcomes.append(call(bench.report()))

    once_before(monkeypatch, "_read_results", clear_and_overtake)
    outcomes.append(call(bench.report()))
    expect_equal((revealed(outcomes), bench.reports_spent()), (1, 1))


def test_a_stale_release_leaves_the_new_holder_locked(bench: Bench) -> None:
    seen: list[bool] = []

    def hold():
        with internals["_ledger_held"](bench.key):
            yield

    old, first = contextvars.copy_context(), hold()

    def new_holder() -> None:
        with internals["_ledger_held"](bench.key):
            old.run(first.close)
            seen.append(bench.lock.exists())

    old.run(next, first)
    bench.lock.unlink()
    contextvars.copy_context().run(new_holder)
    expect_equal(seen, [True])


def test_racing_waiters_charge_once_for_each_comparison(bench: Bench) -> None:
    bench.kill_a_gate()
    bench.age(DAY)
    outcomes = bench.race(_RACERS)
    expect_equal(revealed(outcomes), bench.spent())
    expect(str(outcomes), ok=1 <= revealed(outcomes) <= CAP)


def test_a_slow_live_holder_keeps_its_lock(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two stalls that together outlast the lease, with a charge between them."""
    contender: list[Outcome] = []

    def stall_again() -> None:
        bench.age(_STALL)
        contender.append(call(bench.gate()))

    once_before(monkeypatch, "_read_results", lambda: bench.age(_STALL))
    once_before(monkeypatch, "_covers_holdout", stall_again)
    holder = call(bench.gate())
    _expect_contention(contender[0])
    expect_equal((revealed([holder]), bench.spent()), (1, 1))


def test_a_fresh_lock_still_refuses(bench: Bench) -> None:
    bench.kill_a_gate()
    _expect_contention(call(bench.gate()))
    expect_equal(bench.spent(), 0)
