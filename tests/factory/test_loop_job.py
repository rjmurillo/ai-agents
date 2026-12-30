"""``job-start`` and ``job-wait``: a command that outlives the agent's time limit."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop, loop_job
from tests.factory.factory_helpers import check_contains, check_equal, check_flag, printed

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="loop jobs need POSIX")

QUICK = "0.2"
# Waits for the file, but not after its folder is gone: pytest removes the folder
# right after a test, and a process that misses the file must not wait forever.
UNTIL = (
    "import pathlib, time\ngo = pathlib.Path({!r})\n"
    "while go.parent.exists() and not go.exists(): time.sleep(0.02)"
)


@pytest.fixture(autouse=True)
def _jobs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_job, "JOBS", tmp_path / "jobs")
    monkeypatch.setattr(loop_job, "POLL_SECONDS", 0.02)


class Cli:
    """Runs one subcommand and returns its exit code and JSON."""

    def __init__(self, capsys: pytest.CaptureFixture[str]) -> None:
        self.capsys = capsys

    def __call__(self, *argv: str) -> tuple[int, dict[str, Json]]:
        code = improvement_loop.main(argv)
        return code, printed(self.capsys)

    def start(self, code: str, name: str = "gate") -> tuple[int, dict[str, Json]]:
        return self("job-start", "--name", name, "--", sys.executable, "-c", code)

    def wait(self, minutes: str = QUICK) -> tuple[int, dict[str, Json]]:
        return self("job-wait", "--name", "gate", "--minutes", minutes)


@pytest.fixture
def cli(capsys: pytest.CaptureFixture[str]) -> Cli:
    return Cli(capsys)


@pytest.mark.parametrize(("exit_code", "expected"), [(0, 0), (1, 1), (7, 1)])
def test_a_finished_job_reports_the_exit_code_and_the_output(
    cli: Cli, exit_code: int, expected: int
) -> None:
    check_equal(cli.start(f"print('all gates ran'); raise SystemExit({exit_code})")[0], 0)
    code, report = cli.wait()
    check_equal(code, expected, "exit code")
    check_equal((report["state"], report["exit_code"]), ("finished", exit_code))
    check_contains(str(report["tail"]), "all gates ran")
    check_equal(report.get("only_ratchets_at_limit"), False if exit_code else None)


def test_a_failed_gate_says_when_only_the_limit_of_the_ratchets_stopped_it(cli: Cli) -> None:
    lines = (
        "=== Count Ratchets ===",
        "[ERROR] count ratchet(s) did not finish inside the 1800s deadline: merge-tree-ratchet.",
        "=== Validation Summary ===",
        "RESULT: 1 validation(s) blocked the gate",
        "  [FAIL] Count Ratchets reason=legacy.boolean_contract",
        "Fix suggestions:",
    )
    cli.start(f"print({chr(10).join(lines)!r}); raise SystemExit(1)")
    report = cli.wait()[1]
    check_flag(report["only_ratchets_at_limit"], "only the limit", expected=True)


def test_a_wait_that_ends_first_leaves_the_job_and_its_result(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    cli.start(UNTIL.format(str(go)))
    code, report = cli.wait("0")
    check_equal((code, report["state"]), (3, "running"))
    go.touch()
    code, report = cli.wait()
    check_equal((code, report["state"]), (0, "finished"))


def test_the_job_runs_in_its_own_session(cli: Cli) -> None:
    pid = cli.start("import os; print('session', os.getsid(0))")[1]["pid"]
    check_contains(str(cli.wait()[1]["tail"]), f"session {pid}")


def test_a_second_start_is_refused_while_the_job_runs(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    cli.start(UNTIL.format(str(go)))
    code, report = cli.start("raise SystemExit(5)")
    check_equal(code, 1, "second start")
    check_contains(str(report["error"]), "still runs")
    go.touch()
    check_equal(cli.wait()[1]["exit_code"], 0)


def test_a_new_start_drops_the_old_result(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    cli.start("pass")
    check_equal(cli.wait()[0], 0)
    cli.start(UNTIL.format(str(go)) + "\nraise SystemExit(4)")
    check_equal(cli.wait("0")[1]["state"], "running")
    go.touch()
    check_equal(cli.wait()[1]["exit_code"], 4)


def test_a_killed_job_is_lost_only_after_its_command_ended(cli: Cli, tmp_path: Path) -> None:
    go, begun = tmp_path / "go", tmp_path / "begun"
    code = f"open('{begun}', 'w').close()\n{UNTIL.format(str(go))}"
    pid = cast("int", cli.start(code)[1]["pid"])
    while not begun.exists():
        time.sleep(0.02)
    os.kill(pid, signal.SIGKILL)
    check_equal(cli.wait("0.005")[1]["state"], "running", "the command still runs")
    check_equal(cli.start("pass")[0], 1, "a second start")
    go.touch()
    exit_code, report = cli.wait()
    check_equal((exit_code, report["state"]), (3, "lost"))
    check_equal(cli.start("pass")[0], 0, "a start after the command ended")


def test_a_command_that_a_signal_stopped_gives_no_verdict(cli: Cli) -> None:
    cli.start("import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
    code, report = cli.wait()
    check_equal((code, report["state"], report["exit_code"]), (3, "lost", -signal.SIGTERM))


def test_a_killed_wrapper_is_lost_only_after_its_program_ended(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    program = f"[{sys.executable!r}, '-c', {UNTIL.format(str(go))!r}]"
    cli.start(
        f"import os, signal, sys\nos.posix_spawn(sys.executable, {program}, os.environ)\n"
        "os.kill(os.getpid(), signal.SIGKILL)"
    )
    report = cli.wait("0.02")[1]
    second = cli.start("pass")[0]
    go.touch()
    check_equal((report["state"], report["exit_code"]), ("running", -signal.SIGKILL))
    check_equal(second, 1, "a second start")
    check_equal(cli.wait()[1]["state"], "lost")
    check_equal(cli.start("pass")[0], 0, "a start after the program ended")


def test_a_closed_standard_input_does_not_lose_the_locks(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    saved = os.dup(0)
    os.close(0)
    try:
        cli.start(UNTIL.format(str(go)))
    finally:
        os.dup2(saved, 0)
        os.close(saved)
    report = cli.wait("0")[1]
    go.touch()
    check_equal(report["state"], "running")
    check_flag("tail" in report, "a report of a job whose runner ended", expected=False)
    check_equal(cli.wait()[1]["state"], "finished")


@pytest.mark.parametrize(
    ("exit_code", "state"), [(128, "finished"), (137, "lost"), (255, "finished")]
)
def test_a_signal_behind_a_wrapper_gives_no_verdict(cli: Cli, exit_code: int, state: str) -> None:
    cli.start(f"raise SystemExit({exit_code})")
    check_equal(cli.wait()[1]["state"], state)


def test_a_process_that_the_command_leaves_does_not_hold_the_job(cli: Cli, tmp_path: Path) -> None:
    go = tmp_path / "go"
    left = f"[{sys.executable!r}, '-c', {UNTIL.format(str(go))!r}]"
    cli.start(f"import os, sys\nos.posix_spawn(sys.executable, {left}, os.environ)")
    report = cli.wait()[1]
    again = cli.start("pass")[0]
    cli.wait()
    go.touch()
    check_equal((report["state"], again), ("finished", 0))


def test_a_process_that_misses_the_file_ends_with_the_folder(tmp_path: Path) -> None:
    folder = tmp_path / "removed"
    folder.mkdir()
    with subprocess.Popen([sys.executable, "-c", UNTIL.format(str(folder / "go"))]) as process:
        try:
            with pytest.raises(subprocess.TimeoutExpired):
                process.wait(0.5)
            folder.rmdir()
            check_equal(process.wait(30), 0, "exit code")
        finally:
            process.kill()


def test_a_command_that_cannot_start_fails(cli: Cli) -> None:
    check_equal(cli("job-start", "--name", "gate", "--", "no-such-program-here")[0], 0)
    code, report = cli.wait()
    check_equal((code, report["exit_code"]), (1, 127))
    check_contains(str(report["tail"]), "cannot start no-such-program-here")


def test_a_job_that_nobody_started_is_a_config_error(cli: Cli) -> None:
    code, report = cli.wait()
    check_equal(code, 2)
    check_contains(str(report["error"]), "start it with job-start")


@pytest.mark.parametrize("name", ["", "../gate", "Gate", "a/b"])
def test_a_bad_name_is_refused(cli: Cli, tmp_path: Path, name: str) -> None:
    with pytest.raises(SystemExit) as stop:
        cli.start("pass", name)
    check_equal(stop.value.code, 2)
    check_flag((tmp_path / "jobs").exists(), "a folder", expected=False)
