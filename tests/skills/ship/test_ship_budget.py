"""A spent run budget must not start a child or use the create reserve for a push.

No test here gives the scripts a mock as a process. A mock's ``pid`` converts to 1,
which is not a safe signal target. A "must not
start" test replaces ``Popen`` with a function that records the call and raises
before any child object exists. A test that needs a child starts a real one.
"""

from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace

import pytest

from tests.skills.ship.ship_helpers import publish, remote_has_branch, values

_NOOP = [sys.executable, "-c", "pass"]


@pytest.fixture
def clock(scripts, monkeypatch):
    """Advance the ship clock without changing the subprocess or pytest clock."""
    common = scripts[0]
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(common, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(common, "_RUN_DEADLINE", float(common.RUN_BUDGET_SECONDS))
    return clock


def _refuse_children(patch, common) -> list[object]:
    """Replace ``Popen`` with a function that records each call, then raises. No child exists."""
    started: list[object] = []

    def popen(command, **_kwargs):
        started.append(command)
        raise AssertionError(f"a child was started with no time left: {command!r}")

    patch.setattr(common.subprocess, "Popen", popen)
    return started


def _recording_popen(waits: list[float | None], on_start=None):
    """A real ``Popen`` that records the wait ``run`` asks for, then waits with no limit.

    The child is a real process that exits at once, so a short limit cannot flake the test.
    """

    class RecordingPopen(subprocess.Popen):
        def __init__(self, command, **kwargs):
            super().__init__(command, **kwargs)
            if on_start is not None:
                on_start()

        def communicate(self, input=None, timeout=None):
            waits.append(timeout)
            return super().communicate(input)

    return RecordingPopen


@pytest.mark.parametrize("left", [120.0, 119.75, 1.0, 0.0, -0.25])
def test_push_does_not_start_inside_the_create_reserve(
    target, scripts, capsys, monkeypatch, clock, tmp_path, fakes, left
):
    common, _, _, pr = scripts
    real_push = pr._push_now
    started: list[object] = []

    def push(ctx, result):
        clock.now = common.RUN_BUDGET_SECONDS - left
        with monkeypatch.context() as patch:
            seen = _refuse_children(patch, common)
            try:
                return real_push(ctx, result)
            finally:
                started.extend(seen)

    monkeypatch.setattr(pr, "_push_now", push)
    code, lines = publish(scripts, capsys, target.body)
    assert started == [], started
    assert code == 3, lines
    assert lines[-1].startswith("STOP: push-failed git: no time left in the call budget")
    assert not remote_has_branch(tmp_path)
    assert not any(target.token in call for call in fakes.calls())
    assert not values(lines, "PUSH")


@pytest.mark.parametrize("left", [0.0, -0.25])
def test_create_does_not_start_after_the_run_deadline(
    target, scripts, capsys, monkeypatch, clock, tmp_path, fakes, left
):
    common, _, _, pr = scripts
    real_create = pr.create_mod.create_pr
    started: list[object] = []

    def create(*args):
        clock.now = common.RUN_BUDGET_SECONDS - left
        with monkeypatch.context() as patch:
            seen = _refuse_children(patch, common)
            try:
                return real_create(*args)
            finally:
                started.extend(seen)

    monkeypatch.setattr(pr.create_mod, "create_pr", create)
    code, lines = publish(scripts, capsys, target.body)
    assert started == [], started
    assert code == 3, lines
    assert lines[-1].startswith("STOP: pr-create-failed")
    assert "no time left in the call budget" in lines[-1]
    assert values(lines, "PUSH") == ["pushed"]
    assert remote_has_branch(tmp_path)
    assert not any(target.token in call for call in fakes.calls())


class TestChildDeadline:
    @pytest.mark.parametrize("left", [0.0, -0.25])
    @pytest.mark.parametrize("group", [False, True])
    def test_spent_budget_refuses_child(self, scripts, monkeypatch, clock, left, group):
        common = scripts[0]
        clock.now = common.RUN_BUDGET_SECONDS - left
        started = _refuse_children(monkeypatch, common)
        done = common.run(_NOOP, group=group)
        assert common.remaining_seconds() == 0.0
        assert done.returncode == 124
        assert started == []

    @pytest.mark.parametrize("left", [0.25, 120.25])
    def test_deadline_expires_during_command_resolution(self, scripts, monkeypatch, clock, left):
        common = scripts[0]
        clock.now = common.RUN_BUDGET_SECONDS - left
        real_command = common._windows.command

        def command(argv):
            clock.now += 0.25
            return real_command(argv)

        monkeypatch.setattr(common._windows, "command", command)
        started = _refuse_children(monkeypatch, common)
        done = common.run(_NOOP, timeout=0.25)
        assert done.returncode == 124
        assert started == []

    @pytest.mark.parametrize(("left", "cap", "expected"), [(0.25, 180, 0.25), (540, 180, 180)])
    def test_positive_budget_clamps_child_wait(
        self, scripts, monkeypatch, clock, left, cap, expected
    ):
        common = scripts[0]
        clock.now = common.RUN_BUDGET_SECONDS - left
        waits: list[float | None] = []
        monkeypatch.setattr(common.subprocess, "Popen", _recording_popen(waits))
        done = common.run(_NOOP, timeout=cap)
        assert done.returncode == 0, done.stderr
        assert waits == [expected]

    @pytest.mark.parametrize("left", [0.25, 120.25])
    def test_wait_is_clamped_again_after_spawn(self, scripts, monkeypatch, clock, left):
        common = scripts[0]
        clock.now = common.RUN_BUDGET_SECONDS - left
        waits: list[float | None] = []

        def started() -> None:
            clock.now += 0.125

        monkeypatch.setattr(common.subprocess, "Popen", _recording_popen(waits, started))
        done = common.run(_NOOP, timeout=0.25)
        assert done.returncode == 0, done.stderr
        assert waits == [0.125]
