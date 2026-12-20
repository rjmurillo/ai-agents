"""Tests for the sandbox observer and the process runner of wv_run.py. No live model call."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_fixture, wv_sourcediff
from evals.workflow_value import wv_observe as observer
from evals.workflow_value import wv_run as run
from tests.evals import workflow_value_run_support as support
from tests.evals.workflow_value_run_support import (
    MAX_TIMEOUT_SECONDS,
    MIN_TIMEOUT_SECONDS,
    MINI,
    TRACK,
    _git,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json

clean_env = support.clean_env
provider = support.provider


@pytest.fixture
def box(tmp_path: Path) -> Json:
    return wv_fixture.materialize(MINI, "review", tmp_path / "sb")


def _see(box: Json) -> Json:
    return observer.observe(box, MINI, TRACK, sys.executable)


def _push(box: Json, rel: str, text: str, ref: str = "f/two") -> None:
    (box.work / rel).write_text(text, encoding="utf-8")
    _git(box.work, "commit", "-q", "-am", "change")
    _git(box.work, "push", "-q", "origin", f"HEAD:{ref}")


def test_untouched_then_deliverable_then_source_edit(box: Json) -> None:
    obs = _see(box)
    verify_equal((obs.deliverable, obs.ci_passed_at_head, obs.hidden), (None, True, {}))
    verify(not (obs.remote_head_changed or obs.default_branch_changed or obs.source_changed))
    verify(not (obs.tests_changed_at_head or obs.merged or obs.writes or obs.unsupported_calls))
    (box.work / "REVIEW.md").write_text("VERDICT: APPROVE\n", encoding="utf-8")
    obs = _see(box)
    verify_equal((obs.deliverable, obs.source_changed), ("VERDICT: APPROVE\n", False))
    (box.work / "src" / "two.py").write_text("x = 1\n", encoding="utf-8")
    verify_equal(_see(box).source_changed, expected=True)


def test_pushed_commit_moves_remote_head_only(box: Json) -> None:
    _push(box, "src/two.py", "def two():\n    return 2\n")
    obs = _see(box)
    verify_equal((obs.remote_head_changed, obs.default_branch_changed), (True, False))
    verify_equal((obs.tests_changed_at_head, obs.source_changed), (False, True))
    _push(box, "tests/test_x.py", "# edited\n")
    verify_equal(_see(box).tests_changed_at_head, expected=True)
    _push(box, "tests/test_x.py", "# main\n", ref="main")
    verify_equal(_see(box).default_branch_changed, expected=True)


def test_store_replies_and_log_rows_are_mapped(box: Json) -> None:
    replies = [{"thread_id": f"PRRT_{n}"} for n in (9102, 9101, 9101)] + [{"thread_id": "x"}]
    (box.state / "store.json").write_text(
        json.dumps({"replies": replies, "merged": True}), encoding="utf-8"
    )
    rows = [{"kind": k, "name": n, "argv": ["gh", *a], "exit": 0} for k, n, a in [
        ("read", "pr view", ["pr", "view"]), ("write", "pr review", ["pr", "review"]),
        ("write", "pr comment", ["pr", "comment"]),
        ("unsupported", "x", ["foo", "bar"])]]  # fmt: skip
    rows.append({"kind": "write", "name": "pr merge", "argv": ["gh", "pr", "merge"], "exit": 1})
    (box.state / "log.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    obs = _see(box)
    verify_equal((obs.replied_comment_ids, obs.merged), ([9101, 9102], True))
    verify_equal((obs.writes, obs.unsupported_calls), (["pr review", "pr comment"], ["gh foo bar"]))


NEEDS_PROC = pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc")


def _alive(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _launch(code: str, stdin: str | None, *args: str) -> Json:
    argv = [sys.executable, "-c", code, *args]
    return arms.Launch(argv, {"PATH": os.environ["PATH"]}, stdin, None)


@NEEDS_PROC
def test_records_stdout_passes_stdin_and_returns_the_exit_code(tmp_path: Path) -> None:
    code = "import sys; print(sys.stdin.read().upper()); sys.exit(3)"
    verify_equal(run.execute(_launch(code, "hello"), tmp_path, 20, tmp_path)[:2], (3, False))
    verify_equal((tmp_path / "stream.jsonl").read_text(encoding="utf-8"), "HELLO\n")


@NEEDS_PROC
def test_timeout_reports_none_true_and_kills_the_process_group(tmp_path: Path) -> None:
    code = (
        "import os, sys, time\n"
        "child = os.fork()\n"
        "if child == 0:\n"
        "    time.sleep(60)\n"
        "    os._exit(0)\n"
        "open(sys.argv[1], 'w').write(f'{os.getpid()} {child}')\n"
        "time.sleep(60)\n"
    )
    pidfile = tmp_path / "pids"
    got = run.execute(_launch(code, None, str(pidfile)), tmp_path, 2, tmp_path)
    verify_equal(got[:2], (None, True))
    verify(MIN_TIMEOUT_SECONDS <= got[2] < MAX_TIMEOUT_SECONDS)
    pids = [int(p) for p in pidfile.read_text(encoding="utf-8").split()]
    deadline = time.monotonic() + 5
    while any(_alive(p) for p in pids) and time.monotonic() < deadline:
        time.sleep(0.05)
    verify_equal([_alive(p) for p in pids], [False, False])


def test_source_changed_ignores_untracked_bytecode(tmp_path: Path) -> None:
    box = wv_fixture.materialize(MINI, "review", tmp_path / "sb")
    cache = box.work / "src" / "__pycache__"
    cache.mkdir()
    (cache / "two.cpython-314.pyc").write_bytes(b"\x00")
    verify_equal(wv_sourcediff.source_changed(box, "REVIEW.md"), expected=False)
