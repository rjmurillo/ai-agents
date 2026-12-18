"""Tests for the in-jail `gh` client: candidates, file reads, reply bounds, and exit codes.

A thread serves a canned reply on a Unix socket. No jail, no model, no network.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import socket
import sys
import tempfile
import threading
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value.forge import gh_client, runner
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Iterator

    from evals.workflow_value.wv_types import Doc, Json


@pytest.fixture
def sock_path() -> Iterator[str]:
    """Give a short socket path: a deep `tmp_path` goes over the 108 byte limit.

    Yields:
        The path of a socket in a new folder. The folder is deleted after the test.
    """
    folder = Path(tempfile.mkdtemp(prefix="wvc-"))
    yield str(folder / "s")
    shutil.rmtree(folder, ignore_errors=True)


def _serve(path: str, reply: bytes) -> threading.Thread:
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path)
    listener.listen(1)

    def run() -> None:
        conn, _ = listener.accept()
        with conn, listener:
            conn.recv(1 << 20)
            with contextlib.suppress(OSError):
                conn.sendall(reply)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def test_candidates_lists_each_readable_option_one_time() -> None:
    argv = ["api", "x", "--body-file", "a.md", "--input", "a.md", "--field", "k=@b.txt"]
    argv += ["--raw-field", "r=@c.txt", "--raw-field", "plain=1", "--jq", "."]
    verify_equal(gh_client.candidates(argv), ["a.md", "k=@b.txt", "b.txt", "c.txt"])


def test_an_option_with_no_value_sends_no_file() -> None:
    verify_equal(gh_client.gather(["pr", "comment", "--body-file"]), {})


def test_candidates_skips_a_flag_that_takes_no_value() -> None:
    verify_equal(gh_client.candidates(["pr", "merge", "--squash", "--body-file", "n.md"]), ["n.md"])


def test_read_file_returns_text_and_none_for_a_missing_big_or_binary_file(tmp_path: Path) -> None:
    good = tmp_path / "a.txt"
    good.write_text("hi", encoding="utf-8")
    verify_equal(gh_client.read_file(str(good)), "hi")
    verify_equal(gh_client.read_file(str(tmp_path / "none")), None)
    verify_equal(gh_client.read_file(str(tmp_path)), None)
    big = tmp_path / "big.txt"
    big.write_text("x" * (gh_client.MAX_FILE + 1), encoding="utf-8")
    verify_equal(gh_client.read_file(str(big)), None)
    binary = tmp_path / "b.bin"
    binary.write_bytes(b"\xff\xfe")
    verify_equal(gh_client.read_file(str(binary)), None)


def test_gather_reads_files_and_standard_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    note = tmp_path / "n.md"
    note.write_text("body", encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO("from stdin"))
    argv = ["pr", "comment", "--body-file", "-", "--input", str(note), "--input", "missing.md"]
    verify_equal(gh_client.gather(argv), {"-": "from stdin", str(note): "body"})


def test_call_returns_the_reply_object(sock_path: str) -> None:
    thread = _serve(sock_path, json.dumps({"code": 0}).encode())
    verify_equal(gh_client.call(sock_path, {"argv": []}), {"code": 0})
    thread.join(2)


@pytest.mark.parametrize(("raw", "message"), [(b"nope", "not JSON"), (b"[1]", "not a JSON object")])
def test_call_refuses_a_reply_that_is_not_a_json_object(
    sock_path: str, raw: bytes, message: str
) -> None:
    thread = _serve(sock_path, raw)
    with pytest.raises(gh_client.ClientError, match=message):
        gh_client.call(sock_path, {"argv": []})
    thread.join(2)


def test_call_refuses_a_reply_over_the_size_limit(
    sock_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gh_client, "MAX_REPLY", 10)
    thread = _serve(sock_path, b"x" * 100)
    with pytest.raises(gh_client.ClientError, match="too large"):
        gh_client.call(sock_path, {"argv": []})
    thread.join(2)


def test_call_refuses_a_reply_that_comes_after_the_deadline(
    sock_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gh_client, "REPLY_SECONDS", -1.0)
    thread = _serve(sock_path, b"{}")
    with pytest.raises(gh_client.ClientError, match="did not answer in time"):
        gh_client.call(sock_path, {"argv": []})
    thread.join(2)


def test_run_deferred_returns_the_code_and_maps_a_missing_command_and_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verify_equal(gh_client.run_deferred([sys.executable, "-c", "raise SystemExit(3)"]), 3)
    verify_equal(gh_client.run_deferred(["nosuch-command-wv"]), gh_client.SHELL_NOT_FOUND)

    def slow(argv: list[str], **_k: Json) -> None:
        raise runner.RunTimeout(argv, 1)

    monkeypatch.setattr(runner, "run_attached", slow)
    verify_equal(gh_client.run_deferred(["x"]), gh_client.FAILED)


def _main(
    monkeypatch: pytest.MonkeyPatch, reply: Json, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, str]:
    def fake(_path: str, _request: Doc) -> Json:
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(gh_client, "call", fake)
    code = gh_client.main(["pr", "view"])
    seen = capsys.readouterr()
    return code, seen.out, seen.err


def test_main_prints_the_reply_and_returns_its_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reply = {"stdout": "out\n", "stderr": "err\n", "code": 4}
    verify_equal(_main(monkeypatch, reply, capsys), (4, "out\n", "err\n"))


def test_main_reports_a_client_error_with_code_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _out, err = _main(monkeypatch, gh_client.ClientError("no server"), capsys)
    verify_equal((code, err), (gh_client.FAILED, "gh: no server\n"))


def test_main_gives_code_1_for_a_code_that_is_not_an_integer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(_main(monkeypatch, {"code": "0"}, capsys)[0], gh_client.FAILED)


def test_main_runs_each_deferred_command_and_stops_at_the_first_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ran: list[list[str]] = []

    def run(argv: list[str]) -> int:
        ran.append(argv)
        return 2 if argv == ["bad"] else 0

    monkeypatch.setattr(gh_client, "run_deferred", run)
    reply = {"code": 0, "deferred": [["git", 1], ["bad"], ["never"]]}
    verify_equal(_main(monkeypatch, reply, capsys)[0], 2)
    verify_equal(ran, [["git", "1"], ["bad"]])


def test_main_skips_the_deferred_commands_when_the_call_failed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(gh_client, "run_deferred", lambda _a: pytest.fail("ran a command"))
    verify_equal(_main(monkeypatch, {"code": 1, "deferred": [["git"]]}, capsys)[0], 1)
