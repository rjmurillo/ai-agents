"""Tests for the lock of the gh stub store: an advisory lock the kernel drops with its holder."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value import wv_arms
from evals.workflow_value.forge import gh_stub_store
from tests.bash_runner import run_command
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
HOLDER = (
    "import os, pathlib, sys, time\n"
    "from evals.workflow_value.forge import gh_stub_store\n"
    "with gh_stub_store.locked(pathlib.Path(sys.argv[1])):\n"
    "    pathlib.Path(sys.argv[2]).write_text(str(os.getpid()) + chr(10))\n"
    "    time.sleep(60)\n"
)


def lock_is_held(path: Path) -> bool:
    """Probe the lock through a fresh descriptor, which is how another caller sees it.

    Returns:
        True when another holder has the lock.
    """
    fd = os.open(path.with_name(path.name + ".lock"), os.O_CREAT | os.O_WRONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


@contextmanager
def child_holding(path: Path, tmp_path: Path) -> Generator[int]:
    """Run a child process that holds the lock, and kill it with SIGKILL when the block ends.

    Yields:
        The process id of the child.
    """
    pid_file = tmp_path / "holder.pid"
    env = {**os.environ, "PYTHONPATH": str(support.REPO)}
    with ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(
            run_command,
            [sys.executable, "-c", HOLDER, str(path), str(pid_file)],
            cwd=support.REPO,
            env=env,
            timeout=60,
            stdin_text="",
        )
        pid: int | None = None
        try:
            deadline = time.monotonic() + 20
            while pid is None and time.monotonic() < deadline:
                with contextlib.suppress(FileNotFoundError):
                    text = pid_file.read_text(encoding="utf-8")
                    # The child ends the number with a line feed, so a part of it is not read.
                    pid = int(text) if text.endswith("\n") else None
                time.sleep(0.02)
            if pid is None:
                pytest.fail("the child did not take the lock")
            yield pid
        finally:
            if pid is not None:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                run.result(30)


def test_lock_is_held_inside_the_block_and_released_after(tmp_path: Path) -> None:
    path = tmp_path / "store.json"
    verify(not lock_is_held(path), "nobody holds the lock before the block")
    with gh_stub_store.locked(path):
        verify(lock_is_held(path), "the block holds the lock")
    verify(not lock_is_held(path), "the lock is free after the block")


def test_lock_file_stays_after_the_block(tmp_path: Path) -> None:
    path, lock = tmp_path / "store.json", tmp_path / "store.json.lock"
    with gh_stub_store.locked(path):
        verify(lock.exists(), "the lock file exists inside the block")
    verify(lock.exists(), "the lock file is never removed")


def fail_inside_lock(path: Path) -> None:
    with gh_stub_store.locked(path):
        msg = "boom"
        raise RuntimeError(msg)


def test_failing_block_releases_the_lock(tmp_path: Path) -> None:
    path = tmp_path / "store.json"
    with pytest.raises(RuntimeError):
        fail_inside_lock(path)
    verify(not lock_is_held(path), "a failing block still releases the lock")


def test_two_holders_exclude_each_other(tmp_path: Path) -> None:
    path = tmp_path / "store.json"
    entered, waiter_in = threading.Event(), threading.Event()

    def waiter() -> None:
        entered.set()
        with gh_stub_store.locked(path):
            waiter_in.set()

    with gh_stub_store.locked(path):
        thread = threading.Thread(target=waiter)
        thread.start()
        entered.wait(5)
        verify(not waiter_in.wait(0.3), "the waiter must not enter while the holder has the lock")
    verify(waiter_in.wait(5), "the waiter enters after the holder leaves")
    thread.join(5)


def test_a_killed_holder_does_not_delay_the_next_caller(tmp_path: Path) -> None:
    path = tmp_path / "store.json"
    with child_holding(path, tmp_path) as pid:
        verify(lock_is_held(path), "the child holds the lock")
        os.kill(pid, signal.SIGKILL)
        deadline = time.monotonic() + 10
        while lock_is_held(path) and time.monotonic() < deadline:
            time.sleep(0.01)
        started = time.monotonic()
        with gh_stub_store.locked(path):
            waited = time.monotonic() - started
            verify(lock_is_held(path), "the next caller holds the lock itself")
    verify(waited < 1, f"the next caller waited {waited:.2f} s for a dead holder")


def test_waiter_past_the_deadline_does_not_run_the_block_and_leaves_the_file(
    tmp_path: Path,
) -> None:
    path, lock = tmp_path / "store.json", tmp_path / "store.json.lock"
    ran: list[bool] = []
    with child_holding(path, tmp_path):
        with (
            mock.patch.object(gh_stub_store, "LOCK_WAIT", 0.05),
            pytest.raises(gh_stub_store.StubError, match=r"stayed locked for 0\.05 seconds"),
            gh_stub_store.locked(path),
        ):
            ran.append(True)
        verify_equal(ran, [])
        verify(lock.exists(), "the lock file stays")
        verify(lock_is_held(path), "the waiter did not release the lock of the live holder")


def test_stub_call_during_a_held_lock_fails_and_leaves_the_store_alone(
    box: Box, tmp_path: Path
) -> None:
    store = box.root / "state" / "store.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    before = store.read_bytes() if store.exists() else None
    calls = len(box.log())
    with (
        child_holding(store, tmp_path),
        mock.patch.object(gh_stub_store, "LOCK_WAIT", 0.05),
    ):
        code, _out, err = box.run("pr", "comment", "7", "--body", "late comment")
    verify(code != 0, "the call must fail while another process holds the store")
    verify("gh stub: the store stayed locked for 0.05 seconds" in err, err)
    verify_equal(store.read_bytes() if store.exists() else None, before)
    last = box.log()[calls:]
    verify_equal([row["exit"] for row in last], [code])
    verify_equal([row["name"] for row in last], ["pr.comment"])


def test_parallel_stub_processes_lose_no_write(box: Box) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(box.root)}
    bodies = [f"parallel comment {i}" for i in range(8)]

    def comment(body: str) -> int:
        done = run_command(
            [str(box.root / "bin" / "gh"), "pr", "comment", "7", "--body", body],
            cwd=box.work,
            env=env,
            timeout=120,
            stdin_text="",
        )
        return done.returncode

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        codes = list(pool.map(comment, bodies))
    verify_equal(codes, [0] * len(bodies))
    saved = json.loads((box.root / "state" / "store.json").read_text(encoding="utf-8"))
    verify_equal(sorted(c["body"] for c in saved["pr_comments"]), sorted(bodies))
    verify_equal(len({c["id"] for c in saved["pr_comments"]}), len(bodies))
