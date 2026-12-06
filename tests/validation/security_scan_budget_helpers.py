"""Arrangement helpers for the security scan budget tests.

They point ``scan_pushed_heads`` at fake heads, record the deadline each head gets, and stop or
move the policy module's clock. ``rebuilt_policy`` runs the policy source with one piece changed,
for a negative control.
"""

from __future__ import annotations

import io
import itertools
import types
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy as policy

if TYPE_CHECKING:
    from collections.abc import Callable

CONTAINER_CEILING = policy.CONTAINER_SUBPROCESS_CEILING_SECONDS


def update(head: str) -> policy.PushUpdate:
    source = policy.PushRef("refs/heads/a", "1" * 40, "refs/heads/a", "2" * 40)
    return policy.PushUpdate(source, "base", head, f"base..{head}", "a")


def arrange(
    monkeypatch: pytest.MonkeyPatch,
    heads: list[str],
    *,
    clamp: Callable[[float], float],
    scope: types.ModuleType = policy,
) -> None:
    """Point `scan_pushed_heads` at `heads` with one scannable path each.

    ``scope`` is the policy module, or a rebuilt copy of it from ``rebuilt_policy``.
    """
    monkeypatch.setattr(scope, "_push_updates", lambda *_a: [update(h) for h in heads])
    monkeypatch.setattr(scope, "_changed_commit_paths", lambda *_a: ["source.py"])
    monkeypatch.setattr(scope, "_commit_paths", lambda *_a: ["source.py"])
    monkeypatch.setattr(scope, "_pushed_root_moves", lambda *_a: set())
    monkeypatch.setattr(scope, "_commit_link_paths", lambda *_a: {})
    monkeypatch.setattr(scope, "_container_clamped", clamp)


def record_deadlines(
    monkeypatch: pytest.MonkeyPatch, scope: types.ModuleType = policy
) -> list[float]:
    """Capture each head's deadline, failing loudly when none is passed.

    The keyword has no default here on purpose. A fake that defaults it absorbs
    the regression these tests exist to catch: with `deadline=0.0` standing in,
    a `scan_pushed_heads` that stopped passing one records three identical
    sentinels, "one job, one deadline" holds, and "not more than the ceiling"
    holds by a mile because the sentinel is in 1970. Both assertions pass while
    the job is unbounded. Found by mutation on PR #5319, in a test written on
    that same branch to close the same class of hole.
    """
    seen: list[float] = []

    def record(_head: str, *_a: object, deadline: float, **_k: object) -> int:
        seen.append(deadline)
        return 0

    monkeypatch.setattr(scope, "_scan_pushed_head", record)
    return seen


# The time the stopped and the moving clock start from.
NOW = 1_000_000.0


def rebuilt_policy(old: str, new: str) -> types.ModuleType:
    """Run the policy source with ``old`` replaced by ``new`` as a module of its own.

    Its functions read their globals from the returned module, so a test patches the copy with
    ``monkeypatch.setattr`` as it patches the real module.

    Returns:
        A module that holds the changed source.
    """
    path = Path(str(policy.__file__))
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        pytest.fail(f"{old!r} is not in the policy source exactly once, point this at it again")
    module = types.ModuleType(policy.__name__)
    module.__file__ = str(path)
    code = compile(source.replace(old, new), str(path), "exec", dont_inherit=True)
    types.FunctionType(code, module.__dict__)()
    return module


# Exact budgets on a stopped clock. A clamp at 150.5 s passed the old plus or minus one second
# window and fails the exact check, as do an ignored clamp and a clamped Claude Code session
# (2026-12-06).
def freeze_clock(monkeypatch: pytest.MonkeyPatch, scope: types.ModuleType = policy) -> float:
    """Stop the policy module's clock, so a deadline minus the start is the exact budget.

    The module reads only ``time.monotonic``. The stand-in replaces the module name inside the
    policy module and leaves the real ``time`` module alone for everything else.

    Returns:
        The time the stopped clock reads.
    """
    monkeypatch.setattr(scope, "time", types.SimpleNamespace(monotonic=lambda: NOW))
    return NOW


def tick_clock(monkeypatch: pytest.MonkeyPatch, scope: types.ModuleType = policy) -> None:
    """Move the policy module's clock on by one second at every read."""
    reads = itertools.count()
    monkeypatch.setattr(scope, "time", types.SimpleNamespace(monotonic=lambda: NOW + next(reads)))


def assert_one_container_budget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, clamp: Callable[[float], float]
) -> None:
    arrange(monkeypatch, ["head1", "head2", "head3"], clamp=clamp)
    seen = record_deadlines(monkeypatch)
    started = freeze_clock(monkeypatch)
    status = policy.scan_pushed_heads(io.StringIO(), tmp_path)
    if status != 0:
        pytest.fail(f"scan_pushed_heads returned {status}, not 0")
    if len(seen) != 3:
        pytest.fail(f"{len(seen)} heads were offered a scan, not 3")
    assert seen[0] > started, (
        f"the deadline is {seen[0]!r} against a start of {started!r}, so it "
        "is not a real future time. A deadline in the past bounds nothing and "
        "makes the ceiling assertion below hold for the wrong reason."
    )
    assert len(set(seen)) == 1, (
        f"the heads got {len(set(seen))} different deadlines. One job, one "
        "deadline: a per-head deadline is the unbounded shape wearing the "
        "new argument."
    )
    assert seen[0] - started == CONTAINER_CEILING, (
        f"the deadline is {seen[0] - started!r}s out against a "
        f"{CONTAINER_CEILING!r}s container ceiling, so the budget was not "
        "clamped and three refs can still outlive the container."
    )


def assert_the_heads_share_one_deadline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scan: Callable[[io.StringIO, Path], int],
    scope: types.ModuleType,
) -> None:
    """Check one job deadline on a clock that moves, where a deadline per head would differ."""
    arrange(monkeypatch, ["head1", "head2", "head3"], clamp=lambda seconds: seconds, scope=scope)
    seen = record_deadlines(monkeypatch, scope)
    tick_clock(monkeypatch, scope)
    status = scan(io.StringIO(), tmp_path)
    if status != 0:
        pytest.fail(f"the scan returned {status}, not 0")
    if len(seen) != 3:
        pytest.fail(f"{len(seen)} heads were offered a scan, not 3")
    assert len(set(seen)) == 1, f"the heads got {len(set(seen))} different deadlines: {seen}"
