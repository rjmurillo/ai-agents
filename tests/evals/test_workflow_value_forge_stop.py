"""Tests that no forge call outlives the forge server, and that the server counts its calls.

When `serve` ends, the observer reads `state/`. A call still running could write it after that
read, so `serve` waits a bound for the calls in flight, kills and reaps the rest, and only then
deletes its folder. The first group tests the process set (`forge.runner.Live`). The second
group runs a real server with a stand-in interpreter that sleeps, and has a negative control.
No jail, no model, no provider.
"""

from __future__ import annotations

import os
import stat
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_forge_server
from evals.workflow_value.forge import gh_client, gh_stub_store, proc
from evals.workflow_value.forge.runner import Live, RunClosedError, Start, run_start
from tests.evals import workflow_value_forge_support as forge_support
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.bash_runner import CommandResult
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
WAIT = 10.0


def _wait_for(condition: Callable[[], object], what: str) -> None:
    deadline = time.monotonic() + WAIT
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    verify(condition(), what)


def _start(live: Live, timeout: int = 60) -> Start:
    return Start(None, None, timeout, "", live)


def _in_thread(live: Live, argv: list[str], out: list[CommandResult]) -> threading.Thread:
    thread = threading.Thread(target=lambda: out.append(run_start(argv, _start(live))))
    thread.start()
    return thread


def _gone(pid: int) -> bool:
    """Tell whether process `pid` ended. A zombie that its parent has not reaped counts.

    Returns:
        True when the process is gone or is a zombie.
    """
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
    except OSError:
        return True
    return state == "Z"


# ------------------------------------------------------------ the process set


def test_close_kills_and_reaps_a_process_that_outlives_the_grace() -> None:
    live, out = Live(), []
    thread = _in_thread(live, ["sleep", "30"], out)
    _wait_for(lambda: live.count() == 1, "the process did not start")
    verify_equal(live.close(0.1), 1)
    thread.join(WAIT)
    verify(not thread.is_alive())
    verify(out[0].returncode < 0, str(out[0].returncode))
    verify_equal(live.count(), 0)


def test_close_waits_for_a_process_that_ends_inside_the_grace() -> None:
    live, out = Live(), []
    thread = _in_thread(live, ["sh", "-c", "sleep 0.3; echo done"], out)
    _wait_for(lambda: live.count() == 1, "the process did not start")
    verify_equal(live.close(WAIT), 0)
    thread.join(WAIT)
    verify_equal((out[0].returncode, out[0].stdout), (0, "done\n"))


def test_close_kills_the_children_of_the_process_too(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    live, out = Live(), []
    thread = _in_thread(live, ["sh", "-c", f"sleep 30 & echo $! > {pid_file}; wait"], out)
    _wait_for(pid_file.exists, "the child did not start")
    _wait_for(lambda: bool(pid_file.read_text(encoding="utf-8").strip()), "no child pid")
    pid = int(pid_file.read_text(encoding="utf-8"))
    verify_equal(live.close(0.1), 1)
    thread.join(WAIT)
    _wait_for(lambda: _gone(pid), "the child of the killed process still runs")


def test_a_start_after_close_is_refused_and_starts_nothing(tmp_path: Path) -> None:
    live = Live()
    verify_equal(live.close(0.0), 0)
    with pytest.raises(RunClosedError):
        run_start(["touch", str(tmp_path / "started")], _start(live))
    verify(not (tmp_path / "started").exists())
    verify_equal(live.count(), 0)


def test_a_second_close_kills_what_the_first_left() -> None:
    live, out = Live(), []
    thread = _in_thread(live, ["sleep", "30"], out)
    _wait_for(lambda: live.count() == 1, "the process did not start")
    verify_equal(live.close(0.0), 1)
    thread.join(WAIT)
    verify_equal(live.close(0.0), 0)


def test_a_command_over_its_limit_is_killed_and_untracked() -> None:
    live = Live()
    with pytest.raises(proc.RunTimeout):
        run_start(["sleep", "30"], _start(live, timeout=1))
    verify_equal(live.count(), 0)


def test_proc_run_with_a_live_set_keeps_the_timeout_result(tmp_path: Path) -> None:
    live = Live()
    start = Start(tmp_path, {"PATH": os.environ["PATH"]}, None, "", live)
    done = proc.run_live(["sleep", "30"], start, limit=1)
    verify(proc.timed_out(done))
    verify_equal(live.count(), 0)


# ------------------------------------------------------------ the server


def _sleeper(folder: Path) -> Path:
    """Write a stand-in interpreter: `--check` prints ok, any other call sleeps and then writes.

    It writes `started` when the call begins and `late` after two seconds, in `$WV_ROOT`.

    Returns:
        The path of the script.
    """
    path = folder / "sleeper.sh"
    path.write_text(
        '#!/bin/sh\nfor a in "$@"; do [ "$a" = "--check" ] && { echo ok; exit 0; }; done\n'
        'touch "$WV_ROOT/started"\nsleep 2\ntouch "$WV_ROOT/late"\n',
        encoding="utf-8",
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


Stopped = tuple[Path, wv_forge_server.ForgePlan, list[dict[str, object]]]


def _stop_with_a_call_in_flight(tmp_path: Path) -> Stopped:
    marks = tmp_path / "marks"
    marks.mkdir()
    plan = wv_forge_server.plan(marks, str(_sleeper(tmp_path)), [])
    replies: list[dict[str, object]] = []
    with wv_forge_server.serve(plan):
        socket_path = str(plan.folder / wv_forge_server.SOCKET_NAME)
        client = threading.Thread(
            target=lambda: replies.append(gh_client.call(socket_path, {"argv": ["pr", "view"]}))
        )
        client.start()
        _wait_for((marks / "started").exists, "the call did not reach the entry")
    client.join(WAIT)
    return marks, plan, replies


def test_a_call_in_flight_at_stop_is_killed_before_serve_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_forge_server, "DRAIN_SECONDS", 0.2)
    marks, plan, replies = _stop_with_a_call_in_flight(tmp_path)
    verify_equal(plan.calls.count(), 0)
    time.sleep(3.0)
    verify(not (marks / "late").exists(), "the call wrote after the server stopped")
    verify_equal(plan.tally.killed, 1)
    verify(not plan.folder.exists(), "the folder of the server is still there")
    verify("forge call failed" in str(replies[0]["stderr"]), str(replies))


def test_control_without_the_kill_the_call_writes_after_the_server_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_forge_server, "DRAIN_SECONDS", 0.2)
    monkeypatch.setattr(Live, "close", lambda _self, _grace: 0)
    marks, _plan, _replies = _stop_with_a_call_in_flight(tmp_path)
    _wait_for((marks / "late").exists, "the control call never wrote: the test cannot show a kill")


def test_a_call_that_ends_inside_the_drain_is_not_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_forge_server, "DRAIN_SECONDS", WAIT)
    marks, plan, _replies = _stop_with_a_call_in_flight(tmp_path)
    verify((marks / "late").exists(), "serve returned before the call ended")
    verify_equal(plan.tally.killed, 0)


# ------------------------------------------------------------ the count


def _tally(*replies: dict[str, object]) -> wv_forge_server.Tally:
    tally = wv_forge_server.Tally()
    for reply in replies:
        tally.add(reply)
    return tally


def test_a_clean_run_has_no_summary_line() -> None:
    verify_equal(_tally({"code": 0}, {"code": 1}, {"ok": True}).line(), None)


def test_each_reply_is_counted_once_by_outcome() -> None:
    tally = _tally(
        {"code": 0},
        {"code": 1},
        {"code": gh_stub_store.REFUSED_CODE},
        {"code": 1, wv_forge_server.SERVER_ERROR: True},
        {"ok": False},
    )
    verify_equal((tally.served, tally.refused, tally.failed), (2, 1, 1))
    verify_equal(
        tally.line(),
        "forge server: 4 calls, 1 refused, 1 failed, 0 still running at stop and killed",
    )


def test_a_killed_call_shows_in_the_line() -> None:
    tally = _tally({"code": 0})
    tally.add_killed(2)
    verify("2 still running at stop and killed" in str(tally.line()))


def test_a_failure_of_the_entry_process_gives_a_marked_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = proc.CommandResult(["x"], 1, "", "boom")
    monkeypatch.setattr(proc, "run_live", lambda *_a, **_k: done)
    plan = wv_forge_server.ForgePlan(tmp_path, tmp_path / "root", sys.executable, ())
    reply = wv_forge_server.run_call(plan, "{}")
    verify_equal(reply[wv_forge_server.SERVER_ERROR], expected=True)


def test_a_call_after_the_server_closed_its_calls_gives_a_marked_reply(tmp_path: Path) -> None:
    plan = wv_forge_server.ForgePlan(tmp_path, tmp_path / "root", sys.executable, ())
    plan.calls.close(0.0)
    reply = wv_forge_server.run_call(plan, "{}")
    verify("is stopping" in str(reply["stderr"]), str(reply))
    verify_equal(reply[wv_forge_server.SERVER_ERROR], expected=True)


def test_a_refused_call_is_counted_and_printed_at_stop(
    box: Box, capsys: pytest.CaptureFixture[str]
) -> None:
    wv_arms.write_gh_launcher(box.root, sys.executable)
    (box.root / "remote.git" / "commondir").write_text("elsewhere\n", encoding="utf-8")
    plan = wv_forge_server.plan(box.root, sys.executable, [])
    with wv_forge_server.serve(plan):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(box.root),
            gh_client.SOCKET_ENV: str(plan.folder / wv_forge_server.SOCKET_NAME),
        }
        done = forge_support.gh(box.root, env, "pr", "view", cwd=box.work)
    verify_equal(done.returncode, gh_stub_store.REFUSED_CODE)
    verify_equal((plan.tally.refused, plan.tally.failed, plan.tally.served), (1, 0, 0))
    verify("1 refused" in capsys.readouterr().err)
