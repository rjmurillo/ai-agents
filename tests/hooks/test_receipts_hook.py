"""REQ-050 AC-1, AC-2, AC-6 to AC-9, AC-21 and AC-22 for the unregistered receipts hook."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, override

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import CallSpec, TurnSpec, claude_records, lines, present
from tests.run_tool_support import run_tool

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / ".claude" / "hooks" / "invoke_receipts.py"
FOUR_MB = 4 * 1024 * 1024
PRIVATE_OUTPUT = "36 passed in 1.20s\nprivate-output-line"
PROCESS_SECONDS = 2.0
TIMED_RUNS = 3
MIN_HOST_CONFIGS = 2
# Gives the hook the payload file as stdin, because run_tool passes no input.
FROM_FILE = (
    "import runpy, sys; sys.stdin = open(sys.argv[1], encoding='utf-8'); "
    "runpy.run_path(sys.argv[2], run_name='__main__')"
)


# CPU time of the child processes that ended.
def _child_cpu_seconds() -> float:
    times = os.times()
    return times.children_user + times.children_system


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("invoke_receipts_under_test", HOOK)
    spec = present(spec)
    loader = present(spec.loader)
    module = importlib.util.module_from_spec(spec)
    # A hook folder with bytecode in it fails the clean-tree test of its neighbor.
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


hook = _load()


def _write(path: Path, turns: list[TurnSpec]) -> Path:
    path.write_bytes(b"".join(line.rstrip(b"\n") + b"\n" for line in lines(claude_records(turns))))
    return path


def _turn(reply: str) -> TurnSpec:
    return {"calls": [{"run": "pytest -q", "out": PRIVATE_OUTPUT}], "reply": reply}


def _run(
    stdin: str,
    env: dict[str, str] | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[dict[str, str], str]:
    # The parsed stdout and the stderr text of one run, which must exit 0.
    out, err = io.StringIO(), io.StringIO()
    expect_equal(hook.run(io.StringIO(stdin), out, err, env or {}, clock=clock), 0)
    message = json.loads(out.getvalue()) if out.getvalue() else {}
    expect("decision" not in message, "the hook emitted a decision")
    return message, err.getvalue()


def _payload(path: Path | str, **extra: str) -> str:
    return json.dumps({"hook_event_name": "Stop", "transcript_path": str(path), **extra})


def test_one_message_lists_each_settled_stamp_with_its_receipt(tmp_path: Path) -> None:
    reply = "36 tests pass. 12 tests failed. The build passes."
    message, stderr = _run(_payload(_write(tmp_path / "s.jsonl", [_turn(reply)])))

    expect_equal(list(message), ["systemMessage"])
    text = message["systemMessage"]
    expect('proven: tests, "36 tests pass", call 1 (Bash)' in text, f"no receipt line: {text!r}")
    expect("no receipt" not in text, "an unsettled stamp is listed")
    expect("private-output-line" not in text, "tool output leaked")
    expect_equal(stderr, "")


def test_a_contradicted_claim_comes_first(tmp_path: Path) -> None:
    calls: list[CallSpec] = [
        {"run": "git commit -m x", "out": "[topic a1b2c3d] x"},
        {"run": "git push", "out": " ! [rejected] topic -> topic (fetch first)", "ok": False},
    ]
    turn: TurnSpec = {"calls": calls, "reply": "I committed `a1b2c3d`. I pushed it."}
    message, _ = _run(_payload(_write(tmp_path / "s.jsonl", [turn])))

    rows = message["systemMessage"].splitlines()
    expect(rows[0].endswith("1 proven, 1 contradicted."), f"heading: {rows[0]!r}")
    expect(rows[1].startswith("- contradicted: pushed"), f"first stamp: {rows[1]!r}")
    expect("call 2 (Bash)" in rows[1], f"no receipt call: {rows[1]!r}")


def test_the_payload_reply_replaces_a_transcript_that_lags(tmp_path: Path) -> None:
    path = _write(tmp_path / "s.jsonl", [_turn("I will run the tests.")])

    message, _ = _run(_payload(path, last_assistant_message="36 tests pass."))

    expect("1 proven, 0 contradicted" in message["systemMessage"], "payload reply not judged")


@pytest.mark.parametrize("reply", ["The build passes.", "I read the file."])
def test_no_settled_stamp_gives_no_message(tmp_path: Path, reply: str) -> None:
    expect_equal(_run(_payload(_write(tmp_path / "s.jsonl", [_turn(reply)]))), ({}, ""))


def _over_the_cap(folder: Path) -> str:
    path = folder / "big.jsonl"
    path.touch()
    os.truncate(path, 64 * 1024 * 1024 + 1)  # sparse: it takes no disk space
    return _payload(path)


@pytest.mark.parametrize(
    ("stdin", "reason"),
    [
        (lambda _: _payload(""), "no transcript path"),
        (lambda folder: _payload(folder / "none.jsonl"), "transcript missing or unreadable"),
        (_payload, "not a regular file"),
        (_over_the_cap, "transcript over the byte cap"),
        (lambda _: "", "no transcript path"),
        (lambda _: "{not json", "no transcript path"),
        (lambda _: "[1]", "no transcript path"),
        (lambda _: "x" * (hook.MAX_STDIN_BYTES + 1), "no transcript path"),
        (lambda _: json.dumps({"transcript_path": 7}), "no transcript path"),
    ],
    ids=["empty", "missing", "folder", "cap", "no_stdin", "bad_json", "list", "long", "type"],
)
def test_no_readable_transcript_gives_one_reason_on_stderr(
    tmp_path: Path, stdin: Callable[[Path], str], reason: str
) -> None:
    expect_equal(_run(stdin(tmp_path)), ({}, f"receipts: skipped, {reason}\n"))


def test_a_run_over_five_seconds_gives_no_message(tmp_path: Path) -> None:
    ticks = iter([0.0, *[5.1] * 100])
    path = _write(tmp_path / "s.jsonl", [_turn("36 tests pass.")])

    message, stderr = _run(_payload(path), clock=lambda: next(ticks))

    expect_equal(hook.DEADLINE_SECONDS, 5.0)
    expect_equal(message, {})
    expect(stderr.startswith("receipts: skipped, over the "), f"reason: {stderr!r}")
    expect_equal(stderr.count("\n"), 1)


class _Untouchable(io.StringIO):
    @override
    def read(self, size: int | None = -1, /) -> str:
        pytest.fail("the hook read stdin while it was off")


@pytest.mark.parametrize("value", ["0", "off", "OFF", " off "])
def test_the_off_switch_wins_before_any_read(value: str) -> None:
    out, err = io.StringIO(), io.StringIO()

    expect_equal(hook.run(_Untouchable(), out, err, {"AI_AGENTS_RECEIPTS": value}), 0)
    expect_equal((out.getvalue(), err.getvalue()), ("", ""))


@pytest.mark.parametrize("value", ["", "1", "on"])
def test_another_value_keeps_the_hook_on(tmp_path: Path, value: str) -> None:
    path = _write(tmp_path / "s.jsonl", [_turn("36 tests pass.")])

    expect(_run(_payload(path), {"AI_AGENTS_RECEIPTS": value})[0], "no message")


def test_an_internal_error_exits_0_and_names_only_its_type(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: io.TextIOBase) -> int:
        message = "private text"
        raise RuntimeError(message)

    monkeypatch.setattr(hook, "run", broken)

    expect_equal(hook.main(), 0)
    captured = capsys.readouterr()
    expect_equal(captured.out, "")
    expect_equal(captured.err, "receipts: skipped, internal error RuntimeError\n")


# Runs the hook with a payload on a pipe that nobody closes, or with a stdout nobody reads.
OPEN_STDIN = "r, w = os.pipe(); os.write(w, payload); sys.stdin = os.fdopen(r); "
FULL_STDOUT = (
    "r, w = os.pipe(); os.set_blocking(w, False); os.write(w, bytes(2**20)); "
    "os.set_blocking(w, True); "
    "os.dup2(w, 1); sys.stdin = io.StringIO(payload.decode()); "
)
DEAD_STDOUT = (
    "r, w = os.pipe(); os.close(r); os.dup2(w, 1); sys.stdin = io.StringIO(payload.decode()); "
)


# A copy of the hook with another deadline, beside the same library.
def _hook_with_deadline(folder: Path, seconds: float) -> Path:
    script = folder / "plugin" / "hooks" / HOOK.name
    script.parent.mkdir(parents=True)
    try:
        (folder / "plugin" / "lib").symlink_to(HOOK.parents[1] / "lib")
    except (OSError, NotImplementedError):
        pytest.skip("this platform gives no symbolic link")
    old, new = "DEADLINE_SECONDS = 5.0", f"DEADLINE_SECONDS = {seconds}"
    text = HOOK.read_text("utf-8")
    expect_equal(text.count(old), 1)
    script.write_text(text.replace(old, new), "utf-8")
    return script


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        (OPEN_STDIN, "receipts: skipped, over the time budget\n"),
        pytest.param(
            FULL_STDOUT,
            "receipts: skipped, over the time budget\n",
            marks=pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pipe"),
        ),
        pytest.param(
            DEAD_STDOUT,
            "",
            marks=pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pipe"),
        ),
    ],
    ids=["open_stdin", "full_stdout", "dead_stdout"],
)
def test_a_broken_pipe_still_exits_0(tmp_path: Path, setup: str, reason: str) -> None:
    script = _hook_with_deadline(tmp_path, 1.5)
    path = _write(tmp_path / "s.jsonl", [_turn("36 tests pass.")])
    code = (
        "import io, os, runpy, sys; payload = sys.argv[1].encode(); "
        f"{setup}runpy.run_path(sys.argv[2], run_name='__main__')"
    )
    done = run_tool(sys.executable, "-c", code, _payload(path), str(script))
    expect_equal((done.returncode, done.stderr), (0, reason))


def _big_session(path: Path) -> Path:
    call: CallSpec = {
        "run": "pytest -q",
        "out": "tests/test_a.py . line of output\n" * 60 + PRIVATE_OUTPUT,
    }
    turn: TurnSpec = {"calls": [call] * 10, "reply": "36 tests pass."}
    size = sum(len(line) for line in lines(claude_records([turn])))
    return _write(path, [turn] * (FOUR_MB // size + 1))


def test_a_4_mb_transcript_finishes_in_time_and_writes_nothing(tmp_path: Path) -> None:
    home, cwd = tmp_path / "home", tmp_path / "cwd"
    home.mkdir()
    cwd.mkdir()
    path = _big_session(tmp_path / "s.jsonl")
    payload = tmp_path / "payload.json"
    payload.write_text(_payload(path), encoding="utf-8")
    # A busy host can need more than 5 s of wall time, and this test measures CPU time.
    script = _hook_with_deadline(tmp_path, 60.0)
    before = sorted(tmp_path.rglob("*"))
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp_path)}

    argv = (sys.executable, "-c", FROM_FILE, str(payload), str(script))
    taken = []
    for _ in range(TIMED_RUNS):
        start = _child_cpu_seconds()
        done = run_tool(*argv, cwd=cwd, env=env)
        taken.append(_child_cpu_seconds() - start)
        expect_equal((done.returncode, done.stderr), (0, ""))
        expect("proven" in json.loads(done.stdout)["systemMessage"], "no proven stamp")

    expect(path.stat().st_size >= FOUR_MB, "transcript is under 4 MB")
    expect_equal(sorted(tmp_path.rglob("*")), before)
    # Clock kept: REQ-050 AC-21 sets this limit for the whole process. The child takes 0.35 to
    # 0.66 s of wall time (two sets of 5 runs, 2026-12-29), about 3 times headroom. CPU time
    # leaves out the wait for a busy host, where the wall time was 5 s. The fastest run counts,
    # because other work on the host only adds time.
    expect(min(taken) < PROCESS_SECONDS, f"the runs took {taken} s")


def test_no_host_configuration_registers_the_hook() -> None:
    """REQ-050 holds the registration until AC-24, AC-25 and an owner decision."""
    configs = [
        ROOT / "templates" / "hooks" / "dispatch_groups.json",
        ROOT / "src" / "claude" / "hooks" / "hooks.json",
        ROOT / ".claude" / "settings.json",
    ]
    found = [path for path in configs if path.is_file()]

    expect(len(found) >= MIN_HOST_CONFIGS, f"host configs found: {found}")
    expect_equal([path for path in found if "invoke_receipts" in path.read_text("utf-8")], [])
