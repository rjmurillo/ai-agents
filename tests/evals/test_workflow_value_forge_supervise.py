# taste-lint: ignore file-size, one test module per module under test, here the call supervisor.
"""Tests that a served call leaves no process behind, also one that left its process group.

A kill of one process group does not reach a descendant that started its own group or session
(`setsid`, or a nested `timeout`, which makes a group of its own). Such a process would outlive
the forge server and could write `state/` after the observer read it. `forge/supervise.py` is a
child subreaper that kills and reaps every process of the call. The tests run a real process
tree on the real `proc.run_live` path, with a negative control that shows the group kill alone
leaves the tree alive. No jail, no model, no provider.
"""

from __future__ import annotations

import contextlib
import inspect
import os
import signal
import sys
import threading
import time
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_forge_entry, wv_forge_server
from evals.workflow_value.forge import proc, runner, supervise
from evals.workflow_value.forge.runner import Live, Start
from tests.evals import workflow_value_forge_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.forge.runner import CommandResult

PIDS = ("setsid", "timeout", "orphan")
# A call that starts three descendants outside its own process group, then waits:
# `setsid` makes a new session, a nested `timeout` makes a new group, and a subshell that exits
# hands its child to the process that adopts orphans.
TREE = """#!/bin/sh
setsid sh -c 'echo $$ > "$1/setsid.pid"; exec sleep 30' sh "$1" &
timeout 30 sh -c 'echo $$ > "$1/timeout.pid"; exec sleep 30' sh "$1" &
( sleep 30 & echo $! > "$1/orphan.pid" )
echo ready > "$1/ready"
wait
"""


def _tree(folder: Path) -> list[str]:
    script = folder / "tree.sh"
    script.write_text(TREE, encoding="utf-8")
    return ["sh", str(script), str(folder)]


def _pids(folder: Path) -> dict[str, int]:
    return {name: int((folder / f"{name}.pid").read_text(encoding="utf-8")) for name in PIDS}


def _supervised(argv: list[str]) -> list[str]:
    return [
        sys.executable,
        "-I",
        "-c",
        supervise.SUPERVISOR,
        str(wv_forge_server.REPO),
        "--",
        *argv,
    ]


def _run_in_thread(
    argv: list[str], folder: Path, live: Live
) -> tuple[threading.Thread, list[CommandResult]]:
    out: list[CommandResult] = []
    start = Start(folder, {"PATH": os.environ["PATH"]}, None, "", live)
    thread = threading.Thread(target=lambda: out.append(proc.run_live(argv, start, limit=60)))
    thread.start()
    return thread, out


def _pid_text(folder: Path, name: str) -> str:
    path = folder / f"{name}.pid"
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def _ready(folder: Path) -> None:
    support.wait_for((folder / "ready").exists, "the call did not start")
    support.wait_for(lambda: all(_pid_text(folder, n) for n in PIDS), "a descendant did not start")


def _end(pids: dict[str, int]) -> None:
    for pid in pids.values():
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


def test_a_stopped_call_leaves_no_descendant_alive(tmp_path: Path) -> None:
    live = Live()
    thread, _out = _run_in_thread(_supervised(_tree(tmp_path)), tmp_path, live)
    _ready(tmp_path)
    pids = _pids(tmp_path)
    try:
        verify_equal(live.close(0.1), 1)
        thread.join(support.WAIT)
        for name, pid in pids.items():
            support.wait_for(partial(support.gone, pid), f"the {name} process still runs")
    finally:
        _end(pids)


def test_control_the_group_kill_alone_leaves_the_descendants_alive(tmp_path: Path) -> None:
    live = Live()
    thread, _out = _run_in_thread(_tree(tmp_path), tmp_path, live)
    _ready(tmp_path)
    pids = _pids(tmp_path)
    try:
        verify_equal(live.close(0.1), 1)
        thread.join(support.WAIT)
        alive = [name for name, pid in pids.items() if not support.gone(pid)]
        verify("setsid" in alive and "timeout" in alive, f"alive after the group kill: {alive}")
    finally:
        _end(pids)


def test_a_call_that_ends_leaves_no_descendant_alive(tmp_path: Path) -> None:
    script = tmp_path / "leave.sh"
    script.write_text(
        '#!/bin/sh\nsetsid sh -c \'echo $$ > "$1/setsid.pid"; exec sleep 30\' sh "$1" &\n'
        'while [ ! -s "$1/setsid.pid" ]; do sleep 0.02; done\necho done\n',
        encoding="utf-8",
    )
    live = Live()
    start = Start(tmp_path, {"PATH": os.environ["PATH"]}, None, "", live)
    done = proc.run_live(_supervised(["sh", str(script), str(tmp_path)]), start, limit=60)
    verify_equal((done.returncode, done.stdout), (0, "done\n"))
    pid = int((tmp_path / "setsid.pid").read_text(encoding="utf-8"))
    try:
        support.wait_for(lambda: support.gone(pid), "the descendant of an ended call still runs")
    finally:
        _end({"setsid": pid})


@pytest.mark.parametrize(
    ("command", "code"),
    [(["sh", "-c", "exit 7"], 7), (["sh", "-c", "kill -9 $$"], 137), (["true"], 0)],
)
def test_the_supervisor_gives_the_exit_code_of_the_command(command: list[str], code: int) -> None:
    done = proc.run(_supervised(command), Path.cwd(), {"PATH": os.environ["PATH"]}, limit=60)
    verify_equal(done.returncode, code)


def test_the_supervisor_passes_standard_input_and_output(tmp_path: Path) -> None:
    done = proc.run(
        _supervised(["cat"]), tmp_path, {"PATH": os.environ["PATH"]}, limit=60, stdin_text="hi\n"
    )
    verify_equal((done.returncode, done.stdout), (0, "hi\n"))


def test_a_command_that_does_not_exist_gives_the_unavailable_code(tmp_path: Path) -> None:
    done = proc.run(
        _supervised(["no-such-command-wv"]), tmp_path, {"PATH": os.environ["PATH"]}, limit=60
    )
    verify_equal(done.returncode, supervise.UNAVAILABLE)
    verify("supervise:" in done.stderr, done.stderr)


@pytest.mark.parametrize("argv", [["supervise"], ["supervise", "--"], ["supervise", "true"]])
def test_a_call_with_no_command_after_the_dashes_gives_the_usage_code(argv: list[str]) -> None:
    verify_equal(supervise.main(argv), supervise.USAGE)


def test_a_system_with_no_subreaper_runs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(supervise, "become_subreaper", lambda: False)
    marker = tmp_path / "ran"
    code = supervise.main(["supervise", "--", "touch", str(marker)])
    verify_equal(code, supervise.UNAVAILABLE)
    verify(not marker.exists(), "the command ran with no subreaper")


def test_children_lists_a_child_of_this_process_and_no_other(tmp_path: Path) -> None:
    live = Live()
    thread, _out = _run_in_thread(["sleep", "30"], tmp_path, live)
    support.wait_for(lambda: live.count() == 1, "the process did not start")
    try:
        support.wait_for(lambda: bool(supervise.children(os.getpid())), "no child listed")
        verify_equal(supervise.children(1 << 22), [])
    finally:
        live.close(0.0)
        thread.join(support.WAIT)


def test_the_server_starts_each_call_under_the_supervisor(tmp_path: Path) -> None:
    forge = wv_forge_server.ForgePlan(
        tmp_path, tmp_path / "root", "/py", (), Live(), wv_forge_server.Tally()
    )
    argv = wv_forge_server.entry_argv(forge, wv_forge_entry.CHECK_FLAG)
    verify_equal(argv[:4], ["/py", "-I", "-c", supervise.SUPERVISOR])
    dashes = argv.index("--")
    verify_equal(argv[dashes + 1 : dashes + 4], ["/py", "-I", "-c"])
    verify_equal(argv[dashes + 4], wv_forge_entry.ENTRY)
    verify_equal(argv[-1], wv_forge_entry.CHECK_FLAG)


def test_a_real_check_call_runs_under_the_supervisor_and_answers(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    forge = wv_forge_server.ForgePlan(
        tmp_path, root, sys.executable, (), Live(), wv_forge_server.Tally()
    )
    env = {
        "PATH": os.environ["PATH"],
        "LANG": "C.UTF-8",
        wv_forge_entry.ROOT_ENV: str(root),
        wv_forge_entry.BINDS_ENV: "[]",
    }
    start = Start(tmp_path, env, None, "", Live())
    done = proc.run_live(
        wv_forge_server.entry_argv(forge, wv_forge_entry.CHECK_FLAG), start, limit=60
    )
    verify_equal((done.returncode, done.stdout.strip()), (0, "ok"))


BULK = 60  # the same number as the loop bound in STORM
STORM = """#!/bin/sh
i=0
while [ $i -lt 60 ]; do ( sleep 30 & echo $! >> "$1/bulk.pids" ); i=$((i+1)); done
setsid sh -c 'echo $$ > "$1/setsid.pid"; exec sleep 30' sh "$1" &
echo ready > "$1/ready"
wait
"""

# A supervisor that is slow to clean up: on SIGTERM it waits, then it kills its own descendant.
SLOW = """
import os, signal, subprocess, sys, time
folder = sys.argv[1]
child = subprocess.Popen(["sleep", "30"], start_new_session=True)
open(os.path.join(folder, "slow.pid"), "w").write(str(child.pid))
def end(_signum, _frame):
    time.sleep(2.0)
    child.kill()
    child.wait()
    sys.exit(0)
signal.signal(signal.SIGTERM, end)
open(os.path.join(folder, "ready"), "w").write("ready")
time.sleep(60)
"""


def test_a_term_while_the_supervisor_reaps_leaves_no_descendant(tmp_path: Path) -> None:
    script = tmp_path / "storm.sh"
    script.write_text(STORM, encoding="utf-8")
    live = Live()
    thread, _out = _run_in_thread(_supervised(["sh", str(script), str(tmp_path)]), tmp_path, live)
    support.wait_for((tmp_path / "ready").exists, "the call did not start")
    support.wait_for(lambda: bool(_pid_text(tmp_path, "setsid")), "the setsid child did not start")
    support.wait_for(
        lambda: len((tmp_path / "bulk.pids").read_text(encoding="utf-8").split()) == BULK,
        "the bulk children did not start",
    )
    pids = [int(n) for n in (tmp_path / "bulk.pids").read_text(encoding="utf-8").split()]
    pids.append(int(_pid_text(tmp_path, "setsid")))
    supervisors = supervise.children(os.getpid())
    closer = threading.Thread(target=lambda: live.close(0.1))
    closer.start()
    try:
        while closer.is_alive():
            for pid in supervisors:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGTERM)
            time.sleep(0.01)
        thread.join(support.WAIT)
        alive = [pid for pid in pids if not support.gone(pid)]
        verify(not alive, f"alive after the storm: {alive}")
    finally:
        for pid in pids:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


def _slow_call(folder: Path) -> tuple[Live, threading.Thread, int]:
    live = Live()
    argv = [sys.executable, "-I", "-c", SLOW, str(folder)]
    thread, _out = _run_in_thread(argv, folder, live)
    support.wait_for((folder / "ready").exists, "the slow supervisor did not start")
    return live, thread, int(_pid_text(folder, "slow"))


def test_control_a_short_term_grace_cuts_the_cleanup_short(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "TERM_SECONDS", 0.5)
    live, thread, pid = _slow_call(tmp_path)
    try:
        live.close(0.1)
        thread.join(support.WAIT)
        verify(not support.gone(pid), "the descendant ended although the cleanup was cut short")
    finally:
        _end({"slow": pid})


def test_the_term_grace_lets_a_slow_cleanup_finish(tmp_path: Path) -> None:
    live, thread, pid = _slow_call(tmp_path)
    try:
        live.close(0.1)
        thread.join(support.WAIT)
        support.wait_for(lambda: support.gone(pid), "the descendant outlived the cleanup")
        verify(support.gone(pid), "the descendant outlived the cleanup")
    finally:
        _end({"slow": pid})


def test_the_term_grace_outlasts_the_cleanup_bound() -> None:
    limit = inspect.signature(supervise.kill_children).parameters["limit"].default
    verify_equal(limit, runner.CLEANUP_SECONDS)
    verify(runner.TERM_SECONDS > runner.CLEANUP_SECONDS, "TERM_SECONDS must exceed CLEANUP_SECONDS")
