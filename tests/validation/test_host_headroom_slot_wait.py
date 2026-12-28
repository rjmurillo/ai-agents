"""A busy heavy-stage slot delays a push instead of failing it (issue #7843).

- positive: a slot that frees after the pressure wait, and inside the slot
  budget, is granted; the messages name who holds the slots.
- negative: slots that never free still fail closed with exit 3, and a free slot
  under load still waits only for the pressure budget.
- edge: an old, damaged, or missing holder record reads as unknown.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, TypedDict, Unpack

import pytest

from scripts.validation import git_hook_policy, host_headroom, pre_pr_headroom, slot_holder
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

_MINIMUM_SCAN_SECONDS = 240

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the slot lock uses fcntl.flock, which Windows lacks"
)


class _SlotOptions(TypedDict, total=False):
    slot_budget: float | None
    settings: host_headroom.Settings


class _Host:
    """One slot that another push holds until ``frees_at`` on a fake clock."""

    def __init__(self, tmp_path: Path, frees_at: float | None, *, load: float = 1.0) -> None:
        self.settings = host_headroom.Settings(slots=1, max_load=8.0, slot_dir=tmp_path / "slots")
        self.now = 0.0
        self.stream = io.StringIO()
        self._load = load
        self._frees_at = frees_at
        self._holder = contextlib.ExitStack()
        self._holder.enter_context(
            host_headroom.heavy_stage_slot(
                "other-stage", 0, settings=self.settings, load=lambda: 1.0, stream=io.StringIO()
            )
        )

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        if self._frees_at is not None and self.now >= self._frees_at:
            self._holder.close()

    def slot(
        self, stage: str, wait: float, **kwargs: Unpack[_SlotOptions]
    ) -> contextlib.AbstractContextManager[host_headroom.Grant]:
        kwargs["settings"] = self.settings
        return host_headroom.heavy_stage_slot(
            stage,
            wait,
            clock=lambda: self.now,
            sleep=self.sleep,
            load=lambda: self._load,
            stream=self.stream,
            **kwargs,
        )

    def close(self) -> None:
        self._holder.close()


@pytest.fixture
def host(tmp_path: Path, request: pytest.FixtureRequest) -> Callable[..., _Host]:
    def make(frees_at: float | None, *, load: float = 1.0) -> _Host:
        made = _Host(tmp_path, frees_at, load=load)
        request.addfinalizer(made.close)
        return made

    return make


def _in_the_hook(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)


def test_pre_pr_waits_for_a_slot_that_frees_after_the_pressure_wait(
    host: Callable[..., _Host], monkeypatch: pytest.MonkeyPatch
) -> None:
    _in_the_hook(monkeypatch)
    frees_at = 300.0
    busy = host(frees_at)
    monkeypatch.setattr(pre_pr_headroom, "_heavy_stage_slot", busy.slot)
    with pre_pr_headroom.headroom_stage() as waited:
        expect_equal((type(waited), waited), (bool, True))
    expect(frees_at <= busy.now <= frees_at + 10, f"granted at {busy.now}, freed at {frees_at}")


def _patch_semgrep(monkeypatch: pytest.MonkeyPatch, busy: _Host, container_cap: float) -> list[str]:
    """Give semgrep-push one head to scan.

    Returns:
        The list that receives each head the scan stub is given.
    """
    monkeypatch.delenv("CI", raising=False)
    source = git_hook_policy.PushRef("refs/heads/a", "1" * 40, "refs/heads/a", "2" * 40)
    update = git_hook_policy.PushUpdate(source, "base", "head", "base..head", "a")
    scanned: list[str] = []

    def scan(head: str, *_args: Sequence[str] | Path, **_kwargs: float | None) -> int:
        scanned.append(head)
        return 0

    for name, value in {
        "_push_updates": lambda *_a: [update],
        "_changed_commit_paths": lambda *_a: ["source.py"],
        "_commit_paths": lambda *_a: ["source.py"],
        "_commit_link_paths": lambda *_a: {},
        "_pushed_root_moves": lambda *_a: set(),
        "_container_clamped": lambda seconds: min(seconds, container_cap),
        "_heavy_stage_slot": busy.slot,
        "_scan_pushed_head": scan,
    }.items():
        monkeypatch.setattr(git_hook_policy, name, value)
    return scanned


def test_semgrep_waits_for_a_slot_that_frees_after_the_pressure_wait(
    host: Callable[..., _Host], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scanned = _patch_semgrep(monkeypatch, host(500.0), container_cap=float("inf"))
    expect_equal(git_hook_policy.scan_pushed_heads(io.StringIO(""), tmp_path), 0)
    expect_equal(scanned, ["head"])


@pytest.mark.parametrize("container_cap", [150, 700])
def test_semgrep_does_not_wait_for_a_slot_in_a_managed_container(
    host: Callable[..., _Host],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    container_cap: float,
) -> None:
    """The container kills a push at its cap, so a longer wait hides the error."""
    busy = host(500.0)
    scanned = _patch_semgrep(monkeypatch, busy, container_cap=container_cap)
    with pytest.raises(host_headroom.HeadroomTimeoutError) as caught:
        git_hook_policy.scan_pushed_heads(io.StringIO(""), tmp_path)
    expect_equal(caught.value.code, 3)
    expect_equal((busy.now, scanned), (0.0, []))


def test_semgrep_waits_less_after_a_slow_start(
    host: Callable[..., _Host], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The 310 seconds spent before the wait come out of it, not out of the job cap."""
    busy = host(None)
    scanned = _patch_semgrep(monkeypatch, busy, container_cap=float("inf"))
    now = [0.0]

    def slow_commit_paths(*_args: str | Path) -> list[str]:
        now[0] = 310.0
        return ["source.py"]

    monkeypatch.setattr(git_hook_policy, "_commit_paths", slow_commit_paths)
    fake_time = SimpleNamespace(monotonic=lambda: now[0])
    monkeypatch.setattr("scripts.validation.git_hook_policy.time", fake_time)
    with pytest.raises(host_headroom.HeadroomTimeoutError) as caught:
        git_hook_policy.scan_pushed_heads(io.StringIO(""), tmp_path)
    expect_equal((caught.value.code, scanned), (3, []))
    expect_equal(busy.now, pytest.approx(290))


def test_semgrep_keeps_time_to_scan_after_the_longest_slot_wait() -> None:
    policy = git_hook_policy
    expect(
        policy.SEMGREP_HEADROOM_WAIT_SECONDS < policy.SEMGREP_SLOT_WAIT_SECONDS,
        "the slot wait must be longer than the pressure wait",
    )
    scan_seconds = policy.SEMGREP_TIMEOUT_SECONDS - policy.SEMGREP_SLOT_WAIT_SECONDS
    expect(scan_seconds >= _MINIMUM_SCAN_SECONDS, f"only {scan_seconds}s left to scan")


@pytest.mark.parametrize("load", [1.0, 50.0], ids=["quiet", "loaded"])
def test_slots_that_never_free_fail_closed_at_the_slot_budget(
    host: Callable[..., _Host], load: float
) -> None:
    busy = host(None, load=load)
    with (
        pytest.raises(host_headroom.HeadroomTimeoutError) as caught,
        busy.slot("pytest", 60, slot_budget=200),
    ):
        pytest.fail("the stage ran without a slot")
    expect_equal(caught.value.code, 3)
    expect_equal(busy.now, pytest.approx(200))


def test_a_free_slot_under_load_waits_only_for_the_pressure_budget(
    host: Callable[..., _Host],
) -> None:
    loaded = host(None, load=50.0)
    loaded.close()
    with loaded.slot("pytest", 60, slot_budget=200) as grant:
        expect_equal(grant.slot, 0)
        expect_equal((type(grant.headroom), grant.headroom), (bool, False))
    expect_equal(loaded.now, pytest.approx(60))


def test_a_loaded_host_with_busy_slots_waits_for_the_slot(host: Callable[..., _Host]) -> None:
    frees_at = 120.0
    busy = host(frees_at, load=50.0)
    with busy.slot("pytest", 60, slot_budget=200) as grant:
        expect_equal(grant.slot, 0)
        expect_equal((type(grant.headroom), grant.headroom), (bool, False))
    expect(frees_at <= busy.now <= frees_at + 10, f"granted at {busy.now}, freed at {frees_at}")
    out = busy.stream.getvalue()
    expect("waiting up to 60s for host headroom: load average" in out, f"no load wait in: {out!r}")
    expect("waiting up to 200s for host headroom: all 1 heavy" in out, f"no slot wait in: {out!r}")


def test_the_messages_name_who_holds_the_slots(host: Callable[..., _Host]) -> None:
    busy = host(None)
    with (
        pytest.raises(host_headroom.HeadroomTimeoutError),
        busy.slot("pytest", 0, slot_budget=30),
    ):
        pytest.fail("the stage ran without a slot")
    waiting, error = busy.stream.getvalue().splitlines()
    for line in (waiting, error):
        holder = f"slot 0: other-stage, pid {os.getpid()}, held 0s, in {Path.cwd()}"
        expect(holder in line, f"{holder!r} not in {line!r}")


def test_a_released_slot_keeps_no_record(host: Callable[..., _Host]) -> None:
    busy = host(None)
    lock = busy.settings.slot_dir / "slot-0.lock"
    expect_equal(json.loads(lock.read_text(encoding="utf-8"))["stage"], "other-stage")
    busy.close()
    expect_equal(lock.read_bytes(), b"")


def _record(**changes: str | float | None) -> bytes:
    record = {"stage": "pytest", "pid": os.getpid(), "since": time.time(), "cwd": "/w"}
    return json.dumps(record | changes).encode()


def test_a_short_record_replaces_the_long_one_of_a_killed_holder(tmp_path: Path) -> None:
    lock = tmp_path / "slots" / "slot-0.lock"
    lock.parent.mkdir()
    lock.write_bytes(_record(cwd="/w" * 400))
    settings = host_headroom.Settings(slots=1, max_load=8.0, slot_dir=lock.parent)
    with host_headroom.heavy_stage_slot(
        "pytest", 0, settings=settings, load=lambda: 1.0, stream=io.StringIO()
    ):
        expect_equal(json.loads(lock.read_bytes())["cwd"], str(Path.cwd()))


def _holders(busy: _Host) -> str:
    return slot_holder.describe_holders([busy.settings.slot_dir / "slot-0.lock"])


def _finished_pid() -> int:
    pid = os.posix_spawn(sys.executable, [sys.executable, "-c", ""], os.environ)
    os.waitpid(pid, 0)
    return pid


def test_a_slot_file_that_is_a_link_keeps_its_target(tmp_path: Path) -> None:
    settings = host_headroom.Settings(slots=1, max_load=0.0, slot_dir=tmp_path / "slots")
    settings.slot_dir.mkdir()
    target = tmp_path / "target"
    target.write_text("keep me", encoding="utf-8")
    (settings.slot_dir / "slot-0.lock").symlink_to(target)
    out = io.StringIO()
    with host_headroom.heavy_stage_slot("pytest", 0, settings=settings, stream=out) as claim:
        expect(claim.slot is None, f"claimed slot {claim.slot} through a link")
    expect("cannot use heavy-stage slots" in out.getvalue(), f"no warning in: {out.getvalue()!r}")
    expect_equal(target.read_text(encoding="utf-8"), "keep me")


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"{", id="cut-short"),
        pytest.param(b"\xff\xfe", id="not-utf8"),
        pytest.param(b"[]", id="not-an-object"),
        pytest.param(b"[" * 8000, id="deeply-nested"),
        pytest.param(b"{}", id="no-fields"),
        pytest.param(_record(pid=True), id="pid-is-a-bool"),
        pytest.param(_record(pid=-1), id="pid-is-a-group"),
        pytest.param(_record(pid=10**30), id="pid-too-large"),
        pytest.param(_record(since="now"), id="since-is-text"),
        pytest.param(_record(since=float("nan")), id="since-is-nan"),
        pytest.param(_record(cwd=None), id="no-directory"),
    ],
)
def test_a_damaged_record_reads_as_unknown(host: Callable[..., _Host], content: bytes) -> None:
    busy = host(None)
    (busy.settings.slot_dir / "slot-0.lock").write_bytes(content)
    expect_equal(_holders(busy), "slot 0: holder unknown")


def test_a_record_of_a_finished_process_reads_as_unknown(host: Callable[..., _Host]) -> None:
    """An older checkout takes the lock without replacing the last record."""
    busy = host(None)
    (busy.settings.slot_dir / "slot-0.lock").write_bytes(_record(pid=_finished_pid()))
    expect_equal(_holders(busy), "slot 0: holder unknown")


def test_a_process_of_another_user_counts_as_alive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_pid: int, _signal: int) -> None:
        raise PermissionError

    monkeypatch.setattr(os, "kill", refuse)
    lock = tmp_path / "slot-0.lock"
    lock.write_bytes(_record(pid=1))
    holders = slot_holder.describe_holders([lock])
    expect(holders.startswith("slot 0: pytest, pid 1, held "), f"holder not alive: {holders!r}")


def test_a_slot_budget_below_the_wait_budget_does_not_shorten_the_wait(
    host: Callable[..., _Host],
) -> None:
    busy = host(frees_at=50.0)
    with busy.slot("late-stage", 60, slot_budget=0) as claim:
        expect(claim.slot is not None, "the late stage got no slot")


def test_a_long_record_gives_a_short_message(host: Callable[..., _Host]) -> None:
    busy = host(None)
    lock = busy.settings.slot_dir / "slot-0.lock"
    lock.write_bytes(_record(stage="s" * 3000, cwd="/w" * 1500 + "/end"))
    holders = _holders(busy)
    expect(holders.endswith("/end"), f"the end of the folder is cut: {holders!r}")
    expect("s" * 201 not in holders, f"the stage is not cut: {holders!r}")
    expect("/w" * 101 not in holders, f"the folder is not cut: {holders!r}")


def test_control_characters_do_not_reach_the_terminal(host: Callable[..., _Host]) -> None:
    busy = host(None)
    (busy.settings.slot_dir / "slot-0.lock").write_bytes(_record(cwd="/w\x1b[2J\nERROR"))
    holders = _holders(busy)
    expect(holders.endswith("in /w?[2J?ERROR"), f"control characters kept: {holders!r}")


def test_a_record_that_cannot_be_written_still_grants_the_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: int) -> None:
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(os, "ftruncate", refuse)
    settings = host_headroom.Settings(slots=1, max_load=8.0, slot_dir=tmp_path / "slots")
    stream = io.StringIO()
    with host_headroom.heavy_stage_slot(
        "pytest", 0, settings=settings, load=lambda: 1.0, stream=stream
    ) as grant:
        expect_equal(grant.slot, 0)
    expect_equal(stream.getvalue(), "")
