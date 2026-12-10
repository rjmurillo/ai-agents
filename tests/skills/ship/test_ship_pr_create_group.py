"""The PR create runs in its own process group off Windows, on both hosts (issue #7807).

``ship_pr.py publish`` once ran the create with no process group. A timeout
killed the direct child only, so the ``gh`` or ``az`` grandchild kept running
and could still open a PR after ``STOP: pr-create-failed``. The GitHub create
(``new_pr.py``) had the group; the Azure DevOps create (``az``) did not. Every
case here runs for both hosts through the ``target`` fixture. A signal during
the create is in ``test_ship_pr_create_signal.py``.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from tests.skills.ship.ship_helpers import (
    alive,
    assert_dead,
    publish,
    reap,
    recording_popen,
    values,
)

posix_only = pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX only")


def spy_on_create(monkeypatch, common, token: str) -> list[dict]:
    """Record the keyword arguments of the create call; every call still runs for real."""
    real_run = common.run
    seen: list[dict] = []

    def spy(argv, *args, **kwargs):
        if token in argv:
            seen.append(kwargs)
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(common, "run", spy)
    return seen


@posix_only
class TestCreateTimeoutKillsTheGroup:
    def test_a_timeout_kills_the_grandchild(self, target, scripts, capsys, monkeypatch, tmp_path):
        pid_file = tmp_path / "grandchild.pid"
        target.grandchild_on_create(pid_file)
        monkeypatch.setattr(scripts[3].create_mod, "PR_TIMEOUT_SECONDS", 2)
        try:
            code, lines = publish(scripts, capsys, target.body)
            assert code == 3, lines
            assert values(lines, "PUSH") == ["pushed"]
            assert lines[-1].startswith("STOP: pr-create-failed "), lines
            assert "timed out after 2s (rerun publish; it detects an existing PR)" in lines[-1]
            assert_dead(pid_file)
        finally:
            reap(pid_file)

    def test_a_create_that_ends_in_time_leaves_its_grandchild_alone(
        self, target, scripts, capsys, tmp_path
    ):
        """Only a timeout or a signal kills the group; a normal create does not."""
        pid_file = tmp_path / "daemon.pid"
        target.grandchild_on_create(pid_file, wait=False)
        try:
            code, lines = publish(scripts, capsys, target.body)
            assert code == 0, lines
            assert lines[-1] == "NEXT: discharge"
            assert alive(int(pid_file.read_text(encoding="utf-8")))
        finally:
            reap(pid_file)


class TestCreateGroupFlag:
    """The flag itself, so Windows is covered with no real Windows process."""

    def test_windows_runs_the_create_with_no_group(self, target, scripts, capsys, monkeypatch):
        seen = spy_on_create(monkeypatch, scripts[0], target.token)
        monkeypatch.setattr(scripts[0], "on_windows", lambda: True)
        code, lines = publish(scripts, capsys, target.body)
        assert code == 0, lines
        assert [call["group"] for call in seen] == [False]

    @posix_only
    def test_posix_runs_the_create_in_a_group(self, target, scripts, capsys, monkeypatch):
        seen = spy_on_create(monkeypatch, scripts[0], target.token)
        monkeypatch.setattr(scripts[0], "on_windows", lambda: False)
        code, lines = publish(scripts, capsys, target.body)
        assert code == 0, lines
        assert [call["group"] for call in seen] == [True]

    def test_the_create_keeps_its_timeout_and_work_tree(self, target, scripts, capsys, monkeypatch):
        seen = spy_on_create(monkeypatch, scripts[0], target.token)
        assert scripts[3].create_mod.PR_TIMEOUT_SECONDS == 180
        code, lines = publish(scripts, capsys, target.body)
        assert code == 0, lines
        assert [(call["timeout"], call["cwd"]) for call in seen] == [(180, target.repo.resolve())]


class TestCreateBudgetClamp:
    """``common.run`` clamps the create to the time left in the run budget."""

    @pytest.mark.parametrize(
        ("remaining", "expected"),
        [(540.0, 180), (120.0, 120.0), (1.0, 1.0)],
        ids=["room-to-spare", "reserve-only", "one-second-left"],
    )
    def test_the_create_child_timeout_fits_the_budget(
        self, target, scripts, capsys, monkeypatch, remaining, expected
    ):
        common = scripts[0]
        real_run = common.run
        seen: list[float | None] = []

        def run(argv, *args, **kwargs):
            if target.token not in argv:
                return real_run(argv, *args, **kwargs)
            # Freeze the budget only during create. The real child waits without a limit,
            # so the recorded timeout can be tested without depending on machine speed.
            with monkeypatch.context() as patch:
                patch.setattr(common, "time", SimpleNamespace(monotonic=lambda: 0.0))
                patch.setattr(common, "remaining_seconds", lambda: remaining)
                patch.setattr(common.subprocess, "Popen", recording_popen(seen))
                return real_run(argv, *args, **kwargs)

        monkeypatch.setattr(common, "run", run)
        code, lines = publish(scripts, capsys, target.body)
        assert code == 0, lines
        assert seen == [expected]
