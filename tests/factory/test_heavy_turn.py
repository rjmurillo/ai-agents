"""Tests for the shared heavy turn: one command at a time, after a wait for a low load."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.factory import heavy_turn
from scripts.factory.loop_proof import sandbox
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

fcntl = pytest.importorskip("fcntl", reason="the turn needs POSIX file locks")

SCRIPT = Path(heavy_turn.__file__)
REPO = SCRIPT.parents[2]
NO_WAIT = ("--load-wait", "0")
# The suite can run in a background job that ignores SIGINT, so each test sets the action itself.
WITH_SIGINT = "import os, signal, sys; signal.signal(2, getattr(signal, sys.argv[1]))"
WITH_SIGINT += "; os.execv(sys.argv[2], sys.argv[2:])"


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


def _until(ready: Callable[[], bool]) -> None:
    end = time.monotonic() + 30
    while not ready():
        expect(time.monotonic() < end, "the state did not come in 30 s")
        time.sleep(0.02)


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


def test_a_second_turn_waits_for_the_first(tmp_path: Path) -> None:
    lock, ran = tmp_path / "turn.lock", tmp_path / "ran"
    command = [sys.executable, str(SCRIPT), "--lock", str(lock), *NO_WAIT, "--", "touch", str(ran)]
    with lock.open("a", encoding="utf-8") as first:
        # A shared lock lets another shared lock in, so this fails when a turn is not exclusive.
        fcntl.flock(first, fcntl.LOCK_SH)
        second = subprocess.Popen(command, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        with pytest.raises(subprocess.TimeoutExpired):
            second.wait(timeout=1)
        expect(not ran.exists(), "the second command ran inside the first turn")
    log = second.communicate(timeout=30)[1]
    expect_equal((second.returncode, ran.exists()), (0, True))
    expect(log.index("waiting for the turn") < log.index("got the turn"), log)


def test_a_lock_file_without_write_access_is_enough(tmp_path: Path) -> None:
    lock = tmp_path / "turn.lock"
    lock.touch(mode=0o400)
    done = _turn(lock, *NO_WAIT, "--", "echo", "ran")
    expect_equal((done.returncode, done.stdout), (0, "ran\n"))


def test_the_load_wait_starts_after_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / "turn.lock"
    seen: list[tuple[float, float, bool]] = []

    def wait(max_load: float, limit: float) -> float:
        seen.append((max_load, limit, _is_free(lock)))
        return 0.0

    monkeypatch.setattr(heavy_turn, "wait_for_calm", wait)
    expect_equal(heavy_turn.run_turn(["true"], lock, 14, 300), 0)
    expect_equal(seen, [(14, 300, False)])


def test_the_short_call_uses_the_lock_of_the_sandboxes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    def turn(*call: object) -> int:
        calls.append(call)
        return 0

    monkeypatch.setattr(heavy_turn, "run_turn", turn)
    expect_equal(heavy_turn.main(["--", "true"]), 0)
    expect_equal(calls, [(["true"], Path.home() / sandbox.TURN_LOCK, 14.0, 300.0)])


def test_the_load_is_the_one_of_the_last_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.getloadavg", lambda: (20.0, 2.0, 3.0))
    expect_equal(heavy_turn.one_minute_load(), 20.0)
    expect_equal(heavy_turn.wait_for_calm(14, 0), 20.0)


def test_a_full_log_does_not_change_the_result(tmp_path: Path) -> None:
    command = [sys.executable, str(SCRIPT), "--lock", str(tmp_path / "turn.lock"), *NO_WAIT]
    with Path("/dev/full").open("w", encoding="utf-8") as full:
        done = subprocess.run(
            [*command, "--", "sh", "-c", "echo ran; exit 7"],
            stdout=subprocess.PIPE,
            stderr=full,
            timeout=60,
            check=False,
        )
    expect_equal((done.returncode, done.stdout), (7, b"ran\n"))


def test_a_log_that_recovers_gets_the_stderr_of_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader, writer = os.pipe()
    os.set_blocking(reader, False)
    os.set_blocking(writer, False)

    def drain(*_: float) -> float:
        os.read(reader, 1 << 24)
        return 0.0

    monkeypatch.setattr(heavy_turn, "wait_for_calm", drain)
    saved = os.dup(2)
    os.dup2(writer, 2)
    try:
        with pytest.raises(BlockingIOError):
            while True:
                os.write(writer, b"x" * 4096)
        command = ["sh", "-c", "echo trouble >&2; exit 7"]
        code = heavy_turn.run_turn(command, tmp_path / "turn.lock", 14, 300)
    finally:
        os.dup2(saved, 2)
    log = os.read(reader, 65536).decode()
    for descriptor in (saved, reader, writer):
        os.close(descriptor)
    expect_equal(code, 7)
    expect("got the turn" not in log, "the log was not full before the wait")
    expect(log.index("start, load") < log.index("trouble\n") < log.index("end, exit 7"), log)


def test_a_loaded_host_still_runs_the_command(tmp_path: Path) -> None:
    done = _turn(tmp_path / "turn.lock", "--max-load", "0", *NO_WAIT, "--", "echo", "ran")
    expect_equal((done.returncode, done.stdout), (0, "ran\n"))
    expect_in("got the turn, waits at most 0 s for a load under 0\n", done.stderr)
    expect_in("still loaded after 0 s", done.stderr)


@pytest.mark.parametrize(("script", "code"), [("exit 7", 7), ("kill -TERM $$", 143)])
def test_the_exit_code_is_the_one_of_the_command(tmp_path: Path, script: str, code: int) -> None:
    done = _turn(tmp_path / "turn.lock", *NO_WAIT, "--", "sh", "-c", script)
    expect_equal(done.returncode, code)
    expect_in(f"end, exit {code}\n", done.stderr)


def test_an_option_after_the_separator_goes_to_the_command(tmp_path: Path) -> None:
    done = _turn(tmp_path / "turn.lock", *NO_WAIT, "--", "echo", "--max-load", "x")
    expect_equal(done.stdout, "--max-load x\n")


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        ((), "the following arguments are required: command"),
        (("--load-wait", "-1", "--", "true"), "'-1' is not a number of zero or more"),
        (("--max-load", "nan", "--", "true"), "'nan' is not a number of zero or more"),
        (("--max-load", "abc", "--", "true"), "'abc' is not a number of zero or more"),
        (("--", "no-such-command-x"), "No such file or directory: 'no-such-command-x'"),
        (("--", "/"), "Permission denied: '/'"),
        (("--lock", "/dev/null/x", "--", "true"), "cannot start: "),
    ],
)
def test_a_wrong_call_exits_with_two_and_says_why(
    tmp_path: Path, arguments: tuple[str, ...], reason: str
) -> None:
    done = _turn(tmp_path / "turn.lock", *NO_WAIT, *arguments)
    expect_equal(done.returncode, 2)
    expect_in(reason, done.stderr)
    expect("Traceback" not in done.stderr, done.stderr)


@pytest.mark.parametrize("sent", [signal.SIGKILL, signal.SIGTERM, signal.SIGINT])
def test_the_command_keeps_every_lock_when_a_signal_kills_the_turn(
    tmp_path: Path, sent: signal.Signals
) -> None:
    # A loop job gives its command a second lock, and reads that lock to see if it still runs.
    turn, job, begun, go = (tmp_path / name for name in ("turn", "job", "begun", "go"))
    code = (
        "import pathlib, sys, time\n"
        "begun, go = map(pathlib.Path, sys.argv[1:])\n"
        "begun.touch()\n"
        "while go.parent.exists() and not go.exists(): time.sleep(0.02)"
    )
    command = [sys.executable, "-c", WITH_SIGINT, "SIG_DFL"]
    command += [sys.executable, str(SCRIPT), "--lock", str(turn), *NO_WAIT, "--"]
    command += [sys.executable, "-c", code, str(begun), str(go)]
    with job.open("a", encoding="utf-8") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        started = subprocess.Popen(command, pass_fds=(held.fileno(),))
    _until(begun.exists)
    started.send_signal(sent)
    expect_equal(started.wait(timeout=30), -sent)
    expect_equal((_is_free(turn), _is_free(job)), (False, False))
    go.touch()
    _until(lambda: _is_free(turn) and _is_free(job))


def test_a_background_job_still_ignores_the_interrupt(tmp_path: Path) -> None:
    command = [sys.executable, "-c", WITH_SIGINT, "SIG_IGN", sys.executable, str(SCRIPT)]
    command += ["--lock", str(tmp_path / "turn.lock"), *NO_WAIT, "--"]
    command += ["sh", "-c", "kill -INT $$; echo alive"]
    done = subprocess.run(command, stdout=subprocess.PIPE, timeout=60, check=False)
    expect_equal((done.returncode, done.stdout), (0, b"alive\n"))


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
