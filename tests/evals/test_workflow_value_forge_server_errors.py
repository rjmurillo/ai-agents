"""Tests for the error paths of the forge server and its entry process (ADR-132 rule 4.2).

No jail, no model, no provider. `proc.run_live` is replaced by a stand-in where a test needs a
process that fails, times out, or prints something that is not a reply.
"""

from __future__ import annotations

import io
import json
import shutil
import socket
import sys
import tempfile
import threading
from pathlib import Path

import pytest

from evals.workflow_value import wv_forge_entry, wv_forge_server, wv_relay
from evals.workflow_value.forge import gh_client, gh_stub, gh_stub_remote, gh_stub_store, proc
from evals.workflow_value.forge.runner import Live
from evals.workflow_value.wv_types import Doc, HarnessError, Json
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def _forge(tmp_path: Path) -> wv_forge_server.ForgePlan:
    return wv_forge_server.ForgePlan(
        tmp_path,
        tmp_path / "root",
        sys.executable,
        (),
        Live(),
        wv_forge_server.Tally(),
    )


def _fake_run(monkeypatch: pytest.MonkeyPatch, *, code: int, out: str = "", err: str = "") -> None:
    done = proc.CommandResult(["x"], code, out, err)
    monkeypatch.setattr(proc, "run_live", lambda *_a, **_k: done)


@pytest.mark.parametrize("code", sorted(proc.TIMEOUT_CODES))
def test_a_call_that_hits_the_time_limit_gives_an_error_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    _fake_run(monkeypatch, code=code)
    reply = wv_forge_server.run_call(_forge(tmp_path), "{}")
    verify_equal(reply["code"], wv_forge_server.FAILED)
    verify("did not finish" in str(reply["stderr"]), str(reply))


MAX_STDERR = 400


def test_a_call_that_fails_gives_the_tail_of_its_error_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_run(monkeypatch, code=1, err="x" * 500 + "TAIL")
    reply = wv_forge_server.run_call(_forge(tmp_path), "{}")
    stderr = str(reply["stderr"])
    verify("the forge call failed" in stderr and stderr.rstrip().endswith("TAIL"), stderr)
    verify(len(stderr) < MAX_STDERR, str(len(stderr)))


def test_a_call_that_prints_no_json_gives_an_error_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_run(monkeypatch, code=0, out="not json")
    reply = wv_forge_server.run_call(_forge(tmp_path), "{}")
    verify("gave no reply" in str(reply["stderr"]), str(reply))


@pytest.mark.parametrize("out", ["[1]", "5", "null"])
def test_a_call_that_prints_json_that_is_not_an_object_gives_an_error_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, out: str
) -> None:
    _fake_run(monkeypatch, code=0, out=out)
    reply = wv_forge_server.run_call(_forge(tmp_path), "{}")
    verify("unusable reply" in str(reply["stderr"]), str(reply))


def test_a_call_with_a_reply_over_the_limit_gives_an_error_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    big = json.dumps({"stdout": "x" * (wv_forge_server.MAX_REPLY + 1)})
    _fake_run(monkeypatch, code=0, out=big)
    verify("unusable reply" in str(wv_forge_server.run_call(_forge(tmp_path), "{}")["stderr"]))


def test_a_call_that_prints_an_object_returns_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_run(monkeypatch, code=0, out='{"code": 0, "stdout": "hi"}')
    verify_equal(wv_forge_server.run_call(_forge(tmp_path), "{}"), {"code": 0, "stdout": "hi"})


def test_the_accept_loop_ends_when_the_listener_fails(tmp_path: Path) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        stop = threading.Event()
        wv_forge_server.accept_loop(listener, _forge(tmp_path), stop)
        verify(not stop.is_set())


def test_check_ready_names_a_server_that_does_not_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_a: Json) -> Doc:
        msg = "no socket"
        raise gh_client.ClientError(msg)

    monkeypatch.setattr(gh_client, "call", refuse)
    with pytest.raises(HarnessError, match="the forge server does not answer: no socket"):
        wv_forge_server.check_ready(_forge(tmp_path))


def test_check_ready_refuses_a_reply_that_is_not_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gh_client, "call", lambda *_a: {"ok": False})
    with pytest.raises(HarnessError, match="cannot serve a call"):
        wv_forge_server.check_ready(_forge(tmp_path))


# ---------------------------------------------------------------- the entry process


def test_the_entry_reads_a_bind_list_and_refuses_anything_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, json.dumps(["/a", "/b"]))
    verify_equal(wv_forge_entry.read_binds(), [Path("/a"), Path("/b")])
    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, json.dumps({"a": 1}))
    with pytest.raises(TypeError, match="is not a list"):
        wv_forge_entry.read_binds()


@pytest.mark.parametrize("text", ["[]", '{"argv": "gh"}', "{}", "null"])
def test_the_entry_refuses_a_request_with_no_argv_list(text: str) -> None:
    with pytest.raises(TypeError, match="no argv list"):
        wv_forge_entry.parse_request(text)


def test_the_entry_reads_argv_and_inputs() -> None:
    argv, inputs = wv_forge_entry.parse_request(json.dumps({"argv": ["pr", 1], "inputs": {"a": 2}}))
    verify_equal((argv, inputs), (["pr", "1"], {"a": "2"}))
    verify_equal(wv_forge_entry.parse_request('{"argv": [], "inputs": 3}'), ([], {}))


def test_the_entry_check_flag_prints_ok_with_a_good_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, "[]")
    monkeypatch.setenv(wv_forge_entry.ROOT_ENV, str(tmp_path))
    verify_equal(wv_forge_entry.main([wv_forge_entry.CHECK_FLAG]), 0)
    verify_equal(capsys.readouterr().out, "ok\n")


@pytest.mark.parametrize("missing", [wv_forge_entry.BINDS_ENV, wv_forge_entry.ROOT_ENV])
def test_the_entry_check_flag_fails_when_the_environment_is_incomplete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    missing: str,
) -> None:
    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, "[]")
    monkeypatch.setenv(wv_forge_entry.ROOT_ENV, str(tmp_path / "nowhere"))
    monkeypatch.delenv(missing, raising=False)
    verify_equal(wv_forge_entry.main([wv_forge_entry.CHECK_FLAG]), wv_forge_entry.FAILED)
    verify("forge entry:" in capsys.readouterr().err)


def test_the_entry_gives_a_failure_for_a_bad_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("[]"))
    verify_equal(wv_forge_entry.main([]), wv_forge_entry.FAILED)
    verify("no argv list" in capsys.readouterr().err)


def test_a_stub_that_raises_gives_code_1_and_names_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(_argv: list[str]) -> int:
        msg = "stub broke"
        raise RuntimeError(msg)

    monkeypatch.setenv(wv_forge_entry.BINDS_ENV, "[]")
    # serve_call sets these two module globals; patch them so they reset after the test.
    monkeypatch.setattr(gh_stub_store, "CI_WRAP", None)
    monkeypatch.setattr(gh_stub_remote.STATE, "remote", None)
    monkeypatch.setattr(gh_stub, "main", boom)
    reply = wv_forge_entry.serve_call(json.dumps({"argv": ["pr", "view"]}))
    verify_equal(reply["code"], wv_forge_entry.FAILED)
    verify("RuntimeError: stub broke" in str(reply["stderr"]), str(reply))


def test_a_connection_over_the_limit_is_closed_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_forge_server, "MAX_CONNECTIONS", 0)
    monkeypatch.setattr(wv_forge_server, "ACCEPT_POLL_SECONDS", 0.05)
    folder = Path(tempfile.mkdtemp(prefix="wvf-"))
    listener = wv_relay.bind_unix(folder, wv_forge_server.SOCKET_NAME, 1)
    stop = threading.Event()
    thread = threading.Thread(
        target=wv_forge_server.accept_loop, args=(listener, _forge(tmp_path), stop), daemon=True
    )
    thread.start()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5.0)
            client.connect(str(folder / wv_forge_server.SOCKET_NAME))
            verify_equal(client.recv(10), b"")
    finally:
        stop.set()
        thread.join(5.0)
        listener.close()
        shutil.rmtree(folder, ignore_errors=True)
