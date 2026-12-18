"""The child record of a gate worker: one gate, one path, one set of pids.

``pre_pr_pool_stop`` lets a watch thread record the children of the gate that
runs now, and the main thread of the worker changes that gate. The two threads
share one pair: the record's path and the pids already in it.

Coverage:

- edge: the gate changes at each instruction of one watch pass in turn; the
  next pass still records a child of the new gate in the new gate's record,
  and the record of the gate before it never holds that child. With the path
  and the pids as two fields, a change between the two reads put the child in
  the old record and marked it as known for the new one. With one pair and no
  second look, a change before the child list still put it in the old record.
- positive: the worker's hard exit signals a child through the one helper
  that the caller uses for a recorded child.
- negative: a gate with no record path records nothing.

The first test uses no thread and no sleep. A ``sys.monitoring`` callback on
the watch pass calls the gate change before one chosen instruction, so each run
takes one exact order of the two threads' steps.
"""

from __future__ import annotations

import contextlib
import os
import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool_children, pre_pr_pool_stop
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import CodeType

# One of the tool ids that ``sys.monitoring`` leaves to the application.
_TOOL = 4
# The pass reads the pair, lists the children, and writes: no fewer instructions than this.
_FEWEST_INSTRUCTIONS = 4
# Above the largest pid the kernel gives out, so a wrong path signals no process.
_NO_SUCH_PIDS = (2**30, 2**30 + 1)
_HAS_PROC = pytest.mark.skipif(
    not Path("/proc/self/stat").exists(), reason="a child record needs /proc start times"
)


def _watch_pass(change: Callable[[], None], at: int) -> bool:
    """Run one watch pass and call ``change`` before its instruction number ``at``.

    Returns:
        Whether the pass has an instruction with that number.
    """
    code = pre_pr_pool_stop.record_gate_children.__code__
    monitoring = sys.monitoring
    seen = [0]

    def before_instruction(_code: CodeType, _offset: int) -> None:
        if seen[0] == at:
            change()
        seen[0] += 1

    monitoring.use_tool_id(_TOOL, "watch-pass-test")
    monitoring.register_callback(_TOOL, monitoring.events.INSTRUCTION, before_instruction)
    monitoring.set_local_events(_TOOL, code, monitoring.events.INSTRUCTION)
    try:
        pre_pr_pool_stop.record_gate_children()
    finally:
        monitoring.set_local_events(_TOOL, code, monitoring.events.NO_EVENTS)
        monitoring.register_callback(_TOOL, monitoring.events.INSTRUCTION, None)
        monitoring.free_tool_id(_TOOL)
    return seen[0] > at


def _child_of_the_new_gate_is_recorded(tmp_path: Path, children: list[int], at: int) -> bool | None:
    """Change the gate at instruction ``at`` of one pass, then run one more pass.

    ``children`` is the list that the patched ``child_pids`` reports.

    Returns:
        Whether the new gate's record, and no other, holds its child; ``None``
        past the last instruction.
    """
    old, new = tmp_path / f"{at}.old", tmp_path / f"{at}.new"
    children.clear()

    with contextlib.ExitStack() as gate:
        gate.enter_context(pre_pr_pool_stop.recorded_children(old))

        def next_gate() -> None:
            gate.close()
            gate.enter_context(pre_pr_pool_stop.recorded_children(new))
            # The new gate started a child. This process stands in: it has a start time.
            children.append(os.getpid())

        if not _watch_pass(next_gate, at):
            return None
        pre_pr_pool_stop.record_gate_children()
    mine = f"{os.getpid()} "
    in_old = old.exists() and mine in old.read_text(encoding="utf-8")
    return not in_old and new.exists() and new.read_text(encoding="utf-8").startswith(mine)


@_HAS_PROC
def test_a_gate_change_inside_a_watch_pass_never_loses_a_child_of_the_new_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    children: list[int] = []
    monkeypatch.setattr(pre_pr_pool_stop, "child_pids", lambda: list(children))
    results: list[bool] = []
    while (
        found := _child_of_the_new_gate_is_recorded(tmp_path, children, len(results))
    ) is not None:
        results.append(found)

    expect(
        len(results) >= _FEWEST_INSTRUCTIONS,
        f"The callback saw only {len(results)} instruction(s) of the pass",
    )
    lost = [at for at, recorded in enumerate(results) if not recorded]
    expect_equal(lost, [])


@_HAS_PROC
def test_a_gate_with_no_record_path_records_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pre_pr_pool_stop, "child_pids", lambda: [os.getpid()])

    with pre_pr_pool_stop.recorded_children(None):
        pre_pr_pool_stop.record_gate_children()

    expect_equal(list(tmp_path.iterdir()), [])


def test_the_hard_exit_signals_each_child_through_the_shared_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signalled: list[tuple[int, int]] = []
    exits: list[int] = []
    monkeypatch.setattr(pre_pr_pool_stop, "child_pids", lambda: list(_NO_SUCH_PIDS))
    monkeypatch.setattr(
        pre_pr_pool_children, "signal_child", lambda pid, signum: signalled.append((pid, signum))
    )
    monkeypatch.setattr(os, "_exit", exits.append)

    vars(pre_pr_pool_stop)["_exit_now"]()

    expect_equal(signalled, [(pid, signal.SIGKILL) for pid in _NO_SUCH_PIDS])
    expect_equal(len(exits), 1)
