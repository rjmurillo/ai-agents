"""A waiting run gives its turn away, and a new sandbox needs disk space and a calm host."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.factory.loop_proof import process, turns
from scripts.factory.loop_proof.chain import QUIET
from scripts.friction_judge import recount
from tests.factory.factory_helpers import check_equal, check_flag

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

SHORT = timedelta(seconds=0.2)


class Usage(NamedTuple):
    """The one field that the disk check reads."""

    free: int


@pytest.fixture
def disk(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Set the free space in gigabytes. Each read takes a value, and the last one stays.

    Returns:
        The values.
    """
    values = [100]

    def usage(_: Path) -> Usage:
        value = values.pop(0) if values[1:] else values[0]
        return Usage(value * turns.GIGABYTE)

    monkeypatch.setattr("shutil.disk_usage", usage)
    monkeypatch.setattr(turns, "calm", lambda: True)
    monkeypatch.setattr(turns, "LOOK_AGAIN", 0.01)
    monkeypatch.setattr(process, "_stopped", Event())
    return values


@pytest.fixture
def pool() -> Generator[ThreadPoolExecutor]:
    with ThreadPoolExecutor(2) as threads:
        yield threads


def test_a_waiting_run_lets_one_other_sandbox_work(
    disk: list[int], pool: ThreadPoolExecutor, tmp_path: Path
) -> None:
    given = turns.Turns(1, tmp_path)
    given.start()
    back = pool.submit(given.rest, SHORT)
    given.start()
    check_equal((given.free, given.boxes, len(disk)), (0, 2, 1))
    check_flag(back.done(), "the first run is back", expected=False)
    given.end()
    back.result(30)
    check_equal((given.free, given.boxes), (0, 1))


@pytest.mark.usefixtures("disk")
def test_a_run_that_comes_back_goes_before_a_new_sandbox(
    pool: ThreadPoolExecutor, tmp_path: Path
) -> None:
    given = turns.Turns(1, tmp_path)
    given.start()
    given.returning = 1
    given.end()
    new = pool.submit(given.start)
    with pytest.raises(TimeoutError):
        new.result(0.1)
    given.returning = 0
    new.result(30)


@pytest.mark.parametrize(("boxes", "free"), [(0, [24, 25]), (1, [25, 29, 30])])
def test_a_new_sandbox_waits_for_disk_space(
    disk: list[int], tmp_path: Path, boxes: int, free: list[int]
) -> None:
    disk[:] = free
    given = turns.Turns(2, tmp_path)
    given.boxes = boxes
    given.start()
    check_equal((disk, given.boxes), (free[-1:], boxes + 1))


@pytest.mark.usefixtures("disk")
def test_a_new_sandbox_waits_for_a_calm_host(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    answers = [False, False, True]
    monkeypatch.setattr(turns, "calm", lambda: answers.pop(0))
    given = turns.Turns(1, tmp_path)
    given.start()
    check_equal((answers, given.boxes), ([], 1))


@pytest.mark.usefixtures("disk")
def test_a_run_that_comes_back_does_not_wait_for_a_calm_host(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    given = turns.Turns(1, tmp_path)
    given.start()
    monkeypatch.setattr(turns, "calm", lambda: False)
    given.rest(SHORT)
    check_equal((given.free, given.boxes), (0, 1))


@pytest.mark.parametrize(
    ("load", "memory", "expected"),
    [
        (31.9, "MemAvailable:    9765625 kB", True),
        (32.0, "MemAvailable:    9765625 kB", False),
        (1.0, "MemAvailable:    9765624 kB", False),
        (1.0, "MemFree:        90000000 kB", False),
    ],
)
def test_a_calm_host_has_a_low_load_and_free_memory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, load: float, memory: str, *, expected: bool
) -> None:
    info = tmp_path / "meminfo"
    info.write_text(f"MemTotal:       90000000 kB\n{memory}\n", encoding="utf-8")
    monkeypatch.setattr(turns, "MEMINFO", info)
    monkeypatch.setattr("os.getloadavg", lambda: (load, 99.0, 99.0))
    check_flag(turns.calm(), "the host is calm", expected=expected)


@pytest.mark.usefixtures("disk")
def test_an_interrupt_ends_each_wait(tmp_path: Path) -> None:
    given = turns.Turns(0, tmp_path)
    process.stop_all()
    given.start()
    given.rest(timedelta(hours=1))
    check_equal(given.boxes, 1)


def test_the_wait_is_longer_than_the_quiet_time_of_the_judge() -> None:
    check_flag(vars(recount)["_SESSION_QUIET"] < QUIET, "the wait is long enough", expected=True)
