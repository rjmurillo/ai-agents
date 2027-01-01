"""pre-pr-validation waits for host headroom in the hook only (issue #6725).

- positive: in the hook context a slot is taken with the bounded wait, and the
  run happens inside it.
- negative: a direct run, CI, and a container take no slot and wait zero.
- edge: an expired wait runs when a slot is free or slots are disabled, fails
  closed with exit 3 when all configured slots stay occupied, and the lefthook
  timeout leaves a validation reserve after the maximum wait.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.ci.lefthook_budget_model import flatten, load_config, seconds
from scripts.validation import host_headroom, pre_pr, pre_pr_headroom
from tests.lib.expectations import expect

_EXPECTED_OUTER_CAP = 1200
_MINIMUM_VALIDATION_RESERVE = 480


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, raising=False)
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)


def _recording_slot(events: list[Any], *, headroom: bool = True) -> Any:
    @contextmanager
    def fake(
        stage: str, wait_budget: float, *, slot_budget: float, **_kwargs: Any
    ) -> Iterator[host_headroom.Grant]:
        events.append(("enter", stage, wait_budget, slot_budget))
        try:
            yield host_headroom.Grant(slot=0, headroom=headroom, waited=0.0)
        finally:
            events.append(("exit", stage))

    return fake


def _hook(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")


def test_hook_context_takes_a_slot_with_the_bounded_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _hook(monkeypatch)
    events: list[Any] = []
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", _recording_slot(events))
    with pre_pr_headroom.headroom_stage() as waited:
        events.append(("run",))
    assert waited is True
    assert events == [
        (
            "enter",
            "pre-pr-validation",
            pre_pr_headroom.HEADROOM_WAIT_SECONDS,
            pre_pr_headroom.SLOT_WAIT_SECONDS,
        ),
        ("run",),
        ("exit", "pre-pr-validation"),
    ]


def test_wait_restarts_the_outer_cap_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    _hook(monkeypatch)
    gate = pre_pr_headroom.check_generated_staleness
    monkeypatch.setattr(gate, "_PROCESS_START", 0.0)
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", _recording_slot([]))
    with pre_pr_headroom.headroom_stage():
        assert gate._PROCESS_START > 0.0


def test_direct_run_takes_no_slot_and_waits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[Any] = []
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", _recording_slot(events))
    assert pre_pr_headroom.wait_seconds() == 0
    with pre_pr_headroom.headroom_stage() as waited:
        pass
    assert waited is False
    assert events == []


@pytest.mark.parametrize("off", ["ci", "container"])
def test_ci_and_container_take_no_slot(monkeypatch: pytest.MonkeyPatch, off: str) -> None:
    _hook(monkeypatch)
    events: list[Any] = []
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", _recording_slot(events))
    if off == "ci":
        monkeypatch.setenv("CI", "true")
    else:
        monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: True)
    assert pre_pr_headroom.wait_seconds() == 0
    with pre_pr_headroom.headroom_stage():
        pass
    assert events == []


def test_bad_headroom_setting_still_runs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _hook(monkeypatch)
    monkeypatch.setenv(pre_pr_headroom.host_headroom.SLOTS_ENV, "not-a-number")
    ran: list[bool] = []
    with pre_pr_headroom.headroom_stage() as waited:
        ran.append(True)
    assert ran == [True]
    assert waited is False
    assert "running without a wait" in capsys.readouterr().err


@pytest.mark.parametrize("pressure_clears", [False, True], ids=["sustained", "at-deadline"])
def test_expired_wait_reports_remaining_cap(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *, pressure_clears: bool
) -> None:
    """Admission at the deadline reports the remaining cap even if pressure clears."""
    _hook(monkeypatch)
    elapsed = 0.0

    def clock() -> float:
        return elapsed

    def sleep(delay: float) -> None:
        nonlocal elapsed
        elapsed += delay

    def load() -> float:
        return (
            0.0 if pressure_clears and elapsed >= pre_pr_headroom.HEADROOM_WAIT_SECONDS else 999.0
        )

    monkeypatch.setattr(pre_pr_headroom, "time", SimpleNamespace(monotonic=clock))
    monkeypatch.setattr(pre_pr_headroom.check_generated_staleness, "_PROCESS_START", 0.0)
    real = pre_pr_headroom.host_headroom
    settings = real.Settings(slots=0, max_load=1.0, slot_dir=Path("."))
    monkeypatch.setattr(real, "read_settings", lambda *_a, **_k: settings)
    monkeypatch.setattr(
        pre_pr_headroom,
        "_heavy_stage_slot",
        lambda stage, wait, **kw: real.heavy_stage_slot(
            stage, wait, clock=clock, sleep=sleep, load=load, **kw
        ),
    )
    ran: list[bool] = []
    with pre_pr_headroom.headroom_stage():
        ran.append(True)
    assert ran == [True]
    err = capsys.readouterr().err
    wait = pre_pr_headroom.HEADROOM_WAIT_SECONDS
    expected_admission = (
        f"host headroom after {wait}s; starting."
        if pressure_clears
        else "running pre-pr-validation anyway"
    )
    expected_messages = (expected_admission, f"{1200 - wait}s left under the 1200s Lefthook cap")
    missing = [message for message in expected_messages if message not in err]
    assert not missing


def test_main_runs_the_gates_inside_the_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    # pre_pr imports the stage by package name, so mypy sees one module, not two.
    same = pre_pr.headroom_stage is pre_pr_headroom.headroom_stage
    expect(same, "pre_pr must import scripts.validation.pre_pr_headroom")
    events: list[Any] = []
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", _recording_slot(events))
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.delenv("CI", raising=False)

    def fake_main(argv: list[str] | None) -> int:
        events.append(("run", argv))
        return 7

    monkeypatch.setattr(pre_pr, "_main", fake_main)
    assert pre_pr.main(["--quick"]) == 7
    assert events[0][0] == "enter"
    assert events[1] == ("run", ["--quick"])
    assert events[2] == ("exit", "pre-pr-validation")


def test_lefthook_timeout_leaves_the_validation_reserve() -> None:
    job = next(
        job
        for entry in load_config()["pre-push"]["jobs"]
        for job in flatten(entry)
        if job["name"] == "pre-pr-validation"
    )
    timeout = seconds(job["timeout"])
    assert timeout == pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS == _EXPECTED_OUTER_CAP
    longest_wait = max(pre_pr_headroom.HEADROOM_WAIT_SECONDS, pre_pr_headroom.SLOT_WAIT_SECONDS)
    assert timeout - longest_wait >= _MINIMUM_VALIDATION_RESERVE


@pytest.mark.skipif(sys.platform == "win32", reason="slot locks require fcntl.flock")
def test_exhausted_slots_fail_closed_with_exit_3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC: full slots for SLOT_WAIT_SECONDS fail closed with exit 3, never run uncapped."""
    _hook(monkeypatch)
    monkeypatch.setattr(pre_pr_headroom, "HEADROOM_WAIT_SECONDS", 0.001)
    monkeypatch.setattr(pre_pr_headroom, "SLOT_WAIT_SECONDS", 0.001)
    real = pre_pr_headroom.host_headroom
    settings = real.Settings(slots=1, max_load=48.0, slot_dir=tmp_path / "slots")
    monkeypatch.setattr(real, "read_settings", lambda *_a, **_k: settings)
    monkeypatch.setattr(
        pre_pr_headroom,
        "_heavy_stage_slot",
        lambda stage, wait, **kw: real.heavy_stage_slot(
            stage, wait, load=lambda: 1.0, sleep=lambda _s: None, **kw
        ),
    )
    sentinel_start = 1234.5
    monkeypatch.setattr(pre_pr_headroom.check_generated_staleness, "_PROCESS_START", sentinel_start)
    ran: list[bool] = []
    with real.heavy_stage_slot("holder", 0, settings=settings, load=lambda: 1.0):
        with pytest.raises(real.HeadroomTimeoutError) as exc_info:
            with pre_pr_headroom.headroom_stage():
                ran.append(True)
    assert ran == []
    assert exc_info.value.code == 3
    assert pre_pr_headroom.check_generated_staleness._PROCESS_START == sentinel_start
    err = capsys.readouterr().err
    assert "pre-pr-validation: no free heavy-stage slot" in err
    assert "left under the 1200s Lefthook cap" in err
