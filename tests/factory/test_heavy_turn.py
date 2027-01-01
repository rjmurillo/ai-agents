"""Tests for the shared heavy turn: one command at a time, after a wait for a low load."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.factory import heavy_turn
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from collections.abc import Iterator

fcntl = pytest.importorskip("fcntl", reason="the turn needs POSIX file locks")

SCRIPT = Path(heavy_turn.__file__)
REPO = SCRIPT.parents[2]
NO_WAIT = ("--load-wait", "0")


class _Host:
    """A host whose load and clock the test sets."""

    def __init__(self, *loads: float) -> None:
        self._loads: Iterator[float] = iter(loads)
        self.now = 100.0
        self.sleeps: list[float] = []

    def load(self) -> float:
        return next(self._loads)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now

    def wait(self, limit: float) -> float:
        return heavy_turn.wait_for_calm(
            14, limit, load=self.load, sleep=self.sleep, clock=self.clock
        )


def _turn(lock: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--lock", str(lock), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def _is_free(lock: Path) -> bool:
    with lock.open("a", encoding="utf-8") as other:
        try:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def test_a_calm_host_starts_at_once() -> None:
    host = _Host(13.9)
    expect_equal(host.wait(300), 13.9)
    expect_equal(host.sleeps, [])


def test_the_limit_load_itself_is_not_calm() -> None:
    host = _Host(14.0, 13.0)
    expect_equal(host.wait(300), 13.0)
    expect_equal(host.sleeps, [5.0])


def test_the_wait_ends_when_the_load_drops() -> None:
    host = _Host(30, 20, 3)
    expect_equal(host.wait(300), 3)
    expect_equal(host.sleeps, [5.0, 5.0])


def test_the_wait_ends_at_its_limit_on_a_loaded_host() -> None:
    host = _Host(*[40.0] * 10)
    expect_equal(host.wait(12), 40.0)
    expect_equal(host.sleeps, [5.0, 5.0, 2.0])


def test_a_zero_limit_never_sleeps() -> None:
    host = _Host(40.0)
    expect_equal(host.wait(0), 40.0)
    expect_equal(host.sleeps, [])


def test_the_command_runs_while_the_lock_is_held(tmp_path: Path) -> None:
    lock = tmp_path / "new" / "turn.lock"
    probe = (
        "import fcntl, sys\n"
        "with open(sys.argv[1], 'a') as other:\n"
        "    try: fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "    except BlockingIOError: print('held')\n"
    )
    done = _turn(lock, *NO_WAIT, "--", sys.executable, "-c", probe, str(lock))
    expect_equal((done.returncode, done.stdout), (0, "held\n"))
    expect(_is_free(lock), "the lock is still taken after the command")


def test_the_load_wait_starts_after_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / "turn.lock"
    free: list[bool] = []

    def load() -> float:
        free.append(_is_free(lock))
        return 0.0

    monkeypatch.setattr(heavy_turn, "wait_for_calm", lambda *_: load())
    expect_equal(heavy_turn.run_turn(["true"], lock, 14, 300), 0)
    expect_equal(free, [False])


def test_a_loaded_host_still_runs_the_command(tmp_path: Path) -> None:
    done = _turn(tmp_path / "turn.lock", "--max-load", "0", *NO_WAIT, "--", "echo", "ran")
    expect_equal((done.returncode, done.stdout), (0, "ran\n"))
    expect_in("still loaded after 0 s", done.stderr)


@pytest.mark.parametrize(("script", "code"), [("exit 7", 7), ("kill -TERM $$", 143)])
def test_the_exit_code_is_the_one_of_the_command(tmp_path: Path, script: str, code: int) -> None:
    done = _turn(tmp_path / "turn.lock", *NO_WAIT, "--", "sh", "-c", script)
    expect_equal(done.returncode, code)


def test_an_option_after_the_separator_goes_to_the_command(tmp_path: Path) -> None:
    done = _turn(tmp_path / "turn.lock", *NO_WAIT, "--", "echo", "--max-load", "x")
    expect_equal(done.stdout, "--max-load x\n")


@pytest.mark.parametrize(
    "arguments",
    [
        (),
        ("--load-wait", "-1", "--", "true"),
        ("--max-load", "nan", "--", "true"),
        ("--", "no-such-command-x"),
    ],
)
def test_a_wrong_call_exits_with_two(tmp_path: Path, arguments: tuple[str, ...]) -> None:
    expect_equal(_turn(tmp_path / "turn.lock", *NO_WAIT, *arguments).returncode, 2)


def test_a_job_that_only_waits_in_the_queue_does_not_delay_the_start(tmp_path: Path) -> None:
    # A wait on `pgrep -f pre_pr.py` counted this kind of process and never ended.
    waiter = [sys.executable, "-c", "input()", "scripts/validation/pre_pr.py"]
    with subprocess.Popen(waiter, stdin=subprocess.PIPE) as queued:
        try:
            lock = tmp_path / "turn.lock"
            done = _turn(lock, "--max-load", "1e9", "--load-wait", "50", "--", "echo", "ran")
            expect(queued.poll() is None, "the waiting job ended before the turn")
        finally:
            queued.kill()
    expect_equal((done.returncode, done.stdout), (0, "ran\n"))
    expect_in("(calm)", done.stderr)


def test_the_long_job_prompt_names_this_command() -> None:
    prompt = REPO / ".project-toolkit/factory/improvement-loop/prompts/long-job.md"
    text = " ".join(prompt.read_text(encoding="utf-8").split())
    expect_in("`python3 scripts/factory/heavy_turn.py -- <command>`", text)
