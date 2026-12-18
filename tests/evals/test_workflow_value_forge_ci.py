"""Tests for the check runner of the forge: the jail wrapper and the cache rule (CQ1, CR1)."""

from __future__ import annotations

import json
import shutil
import socket
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value import wv_fixture_run, wv_jail
from evals.workflow_value.forge import check_runner, gh_stub, gh_stub_store
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
SYSTEM_PYTHON = shutil.which("python3", path="/usr/bin:/bin")
NEEDS_BWRAP = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("bwrap") is None or SYSTEM_PYTHON is None,
    reason="needs Linux, bwrap, and a system python3",
)


def _set_command(box: Box, command: list[str], sha: str | None = None) -> str:
    """Set the check command and return the head sha.

    The sha is read before the change: a `pr view` after it would run the new command at the
    default time limit. Pass `sha` to skip that read.
    """
    sha = sha or str(box.pr_field("headRefOid"))
    path = box.root / "state" / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state["ci_command"] = command
    path.write_text(json.dumps(state), encoding="utf-8")
    return sha


def _cache(box: Box, sha: str) -> Path:
    return box.root / "state" / "ci" / f"{sha}.json"


def test_a_timed_out_check_is_not_cached(box: Box) -> None:
    sha = _set_command(box, ["python", "-c", "import time; time.sleep(30)"])
    _cache(box, sha).unlink()
    with mock.patch.object(gh_stub_store, "CI_TIMEOUT", 1):
        result = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(result["passed"], expected=False)
    verify("timed out" in result["log"])
    verify(not _cache(box, sha).exists(), "a timeout left a cache file")


def test_the_next_call_after_a_timeout_runs_the_check_again(box: Box) -> None:
    sha = _set_command(box, ["python", "-c", "import time; time.sleep(30)"])
    _cache(box, sha).unlink()
    with mock.patch.object(gh_stub_store, "CI_TIMEOUT", 1):
        gh_stub.evaluate_ci(box.root, sha)
    _set_command(box, ["python", "-c", "print('ok')"], sha)
    again = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(again["passed"], expected=True)
    verify_equal(json.loads(_cache(box, sha).read_text(encoding="utf-8"))["passed"], expected=True)


def test_a_passed_and_a_failed_check_are_cached(box: Box) -> None:
    sha = _set_command(box, ["python", "-c", "raise SystemExit(3)"])
    _cache(box, sha).unlink()
    verify_equal(gh_stub.evaluate_ci(box.root, sha)["passed"], expected=False)
    verify_equal(json.loads(_cache(box, sha).read_text(encoding="utf-8"))["passed"], expected=False)


def test_an_unknown_commit_is_cached(box: Box) -> None:
    sha = "1" * 40
    result = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(result["passed"], expected=False)
    verify("unknown commit" in result["log"])
    verify(_cache(box, sha).exists(), "an unknown commit was not cached")


def test_the_check_runs_through_the_wrapper_in_a_fresh_export_folder(box: Box) -> None:
    sha = _set_command(box, ["python", "-c", "import os; print(os.getcwd())"])
    _cache(box, sha).unlink()
    seen: list[tuple[list[str], Path]] = []

    def wrap(argv: list[str], folder: Path) -> list[str]:
        seen.append((argv, folder))
        return argv

    with mock.patch.object(gh_stub_store, "CI_WRAP", wrap):
        result = gh_stub.evaluate_ci(box.root, sha)
    verify_equal(len(seen), 1)
    folder = seen[0][1]
    verify(folder != box.root and not folder.is_relative_to(box.root), f"ran in {folder}")
    verify(folder.name.startswith("wv-ci-"))
    verify(not folder.exists(), "the export folder was not deleted")
    verify(Path(result["log"].strip()).name == folder.name, result["log"])


def test_the_harness_runner_and_the_forge_runner_are_one_function() -> None:
    verify(vars(wv_fixture_run)["run_check"] is check_runner.run_check)


def test_run_ci_keeps_its_two_field_result(tmp_path: Path) -> None:
    done = wv_fixture_run.run_ci(tmp_path, ["python", "-c", "print(1)"], sys.executable)
    verify_equal(tuple(done), (True, "1\n"))


def _jail_wrap(folder_binds: list[Path]) -> check_runner.Wrap:
    def wrap(argv: list[str], folder: Path) -> list[str]:
        space = wv_jail.JailSpace(writable=folder, chdir=folder)
        return wv_jail.jail_command(argv, folder_binds, space)

    return wrap


PROBE = """
import os, socket, sys
out = {}
def tried(name, fn):
    try:
        fn(); out[name] = "ok"
    except OSError as exc:
        out[name] = type(exc).__name__
tried("write_here", lambda: open("here.txt", "w").close())
tried("write_etc", lambda: open("/etc/wv-probe", "w").close())
tried("write_usr", lambda: open("/usr/wv-probe", "w").close())
tried("connect", lambda: socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=2))
tried("resolve", lambda: socket.getaddrinfo("example.com", 80))
import json; print(json.dumps(out))
"""


@NEEDS_BWRAP
def test_a_jailed_check_writes_only_its_folder_and_has_no_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    folder = tmp_path / "export"
    folder.mkdir()
    assert SYSTEM_PYTHON
    try:
        done = check_runner.run_check(
            folder,
            ["python", "-c", PROBE, str(port)],
            SYSTEM_PYTHON,
            limit=30,
            wrap=_jail_wrap([]),
        )
    finally:
        listener.close()
    verify(done.passed, done.log)
    result = json.loads(done.log)
    verify_equal(result["write_here"], "ok")
    verify(result["write_etc"] != "ok" and result["write_usr"] != "ok", done.log)
    verify(result["connect"] != "ok", done.log)
    verify(result["resolve"] != "ok", done.log)
