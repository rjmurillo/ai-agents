"""A spent run budget must not start a child or use the create reserve for a push.

A mock PID can convert to 1, which is not a safe signal target. Tests that must
not spawn use a recording function that raises before a child exists. Tests
that need a child use a real process.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.ship_helpers import publish, recording_popen, remote_has_branch, values

_NOOP = [sys.executable, "-c", "pass"]
_STOP_EXIT = 3
_TIMEOUT_EXIT = 124
_CALL_BUDGET = 0.25
_SPAWN_TIME = 0.125


@pytest.fixture
def clock(scripts, monkeypatch):
    """Advance the ship clock without changing the subprocess or pytest clock.

    Returns:
        A clock the test can advance in seconds.
    """
    common = scripts[0]
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(common, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(common.run_budget, "_deadline", float(common.RUN_BUDGET_SECONDS))
    return clock


def _refuse_children(patch, common) -> list[list[str]]:
    """Replace Popen with a recorder that fails before starting a child.

    Returns:
        The list of attempted commands.
    """
    started: list[list[str]] = []

    def popen(command, **_kwargs):
        started.append(command)
        pytest.fail(f"a child was started with no time left: {command!r}")

    patch.setattr(common.subprocess, "Popen", popen)
    return started


@pytest.fixture
def publish_at_budget(target, scripts, capsys, monkeypatch, clock):
    """Spend the run budget just before push or create.

    Returns:
        A publish callable that reports the exit code, lines and spawn attempts.
    """
    common, _, _, pr = scripts

    def run(left, *, before_create):
        started: list[list[str]] = []

        @contextmanager
        def spend_budget():
            clock.now = common.RUN_BUDGET_SECONDS - left
            with monkeypatch.context() as patch:
                seen = _refuse_children(patch, common)
                try:
                    yield
                finally:
                    started.extend(seen)

        if before_create:
            real_create = pr.create_mod.create_pr

            def create(*args):
                with spend_budget():
                    return real_create(*args)

            monkeypatch.setattr(pr.create_mod, "create_pr", create)
        else:
            real_lock = common.push_lock

            @contextmanager
            def lock(*args):
                with real_lock(*args) as state, spend_budget():
                    yield state

            monkeypatch.setattr(common, "push_lock", lock)
        code, lines = publish(scripts, capsys, target.body)
        return code, lines, started

    return run


@pytest.mark.parametrize("left", [120.0, 119.75, 1.0, 0.0, -0.25])
def test_push_does_not_start_inside_the_create_reserve(
    target, publish_at_budget, tmp_path, fakes, left
):
    code, lines, started = publish_at_budget(left, before_create=False)
    verify_equal(started, [])
    verify(code == _STOP_EXIT, str(lines))
    verify(lines[-1].startswith("STOP: push-failed git: no time left in the call budget"))
    verify(not remote_has_branch(tmp_path))
    verify(not any(target.token in call for call in fakes.calls()))
    verify(not values(lines, "PUSH"))


@pytest.mark.parametrize("left", [0.0, -0.25])
def test_create_does_not_start_after_the_run_deadline(
    target, publish_at_budget, tmp_path, fakes, left
):
    code, lines, started = publish_at_budget(left, before_create=True)
    verify_equal(started, [])
    verify(code == _STOP_EXIT, str(lines))
    verify(lines[-1].startswith("STOP: pr-create-failed"))
    verify("no time left in the call budget" in lines[-1])
    verify_equal(values(lines, "PUSH"), ["pushed"])
    verify(remote_has_branch(tmp_path))
    verify(not any(target.token in call for call in fakes.calls()))


@pytest.mark.parametrize("left", [0.0, -0.25])
@pytest.mark.parametrize("group", [False, True])
def test_spent_budget_refuses_child(scripts, monkeypatch, clock, left, group):
    common = scripts[0]
    clock.now = common.RUN_BUDGET_SECONDS - left
    started = _refuse_children(monkeypatch, common)
    done = common.run(_NOOP, group=group)
    verify_equal(common.remaining_seconds(), 0.0)
    verify_equal(done.returncode, _TIMEOUT_EXIT)
    verify_equal(started, [])


@pytest.mark.parametrize("left", [0.25, 120.25])
def test_deadline_expires_during_command_resolution(scripts, monkeypatch, clock, left):
    common = scripts[0]
    clock.now = common.RUN_BUDGET_SECONDS - left
    windows = common.load_sibling("_ship_windows")
    real_command = windows.command

    def command(argv):
        clock.now += _CALL_BUDGET
        return real_command(argv)

    monkeypatch.setattr(windows, "command", command)
    started = _refuse_children(monkeypatch, common)
    done = common.run(_NOOP, timeout=_CALL_BUDGET)
    verify_equal(done.returncode, _TIMEOUT_EXIT)
    verify_equal(started, [])


@pytest.mark.parametrize("budget", [(0.25, 180, 0.25), (540, 180, 180)])
def test_positive_budget_clamps_child_wait(scripts, monkeypatch, clock, budget):
    left, cap, expected = budget
    common = scripts[0]
    clock.now = common.RUN_BUDGET_SECONDS - left
    waits: list[float | None] = []
    monkeypatch.setattr(common.subprocess, "Popen", recording_popen(waits))
    done = common.run(_NOOP, timeout=cap)
    verify(done.returncode == 0, done.stderr)
    verify_equal(waits, [expected])


@pytest.mark.parametrize("left", [0.25, 120.25])
def test_wait_is_clamped_again_after_spawn(scripts, monkeypatch, clock, left):
    common = scripts[0]
    clock.now = common.RUN_BUDGET_SECONDS - left
    waits: list[float | None] = []

    def started() -> None:
        clock.now += _SPAWN_TIME

    monkeypatch.setattr(common.subprocess, "Popen", recording_popen(waits, started))
    done = common.run(_NOOP, timeout=_CALL_BUDGET)
    verify(done.returncode == 0, done.stderr)
    verify_equal(waits, [_CALL_BUDGET - _SPAWN_TIME])
