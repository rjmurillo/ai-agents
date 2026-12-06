"""Proxy, size, deadline, and vacuous-lint limits of api_examples (issue #6506)."""

from __future__ import annotations

import threading
import types
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import api_examples as ax
import pytest

from tests.require_support import require
from tests.step_mutants import mutant_of

WriteDoc = Callable[[str, str], Path]
GOOD_DOC = "```http example=a expect=200\nGET /x\n```\n"
_DEADLINE = 0.4


def _handler(status: int, body: bytes) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


@contextmanager
def _serve(status: int, body: bytes) -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _handler(status, body))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _FakeOpener:
    def __init__(self) -> None:
        self.used = 0

    def open(self, request: Any, timeout: float) -> Any:
        self.used += 1
        raise OSError("fake opener reached")


# Proxies --------------------------------------------------------------------


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8080/x", "http://localhost/x", "http://[::1]:9/x"]
)
def test_loopback_urls_use_the_opener_with_no_proxy(url: str) -> None:
    assert ax._opener_for(url) is ax._DIRECT_OPENER


@pytest.mark.parametrize("url", ["https://api.example.test/x", "http://203.0.113.9/x", "http:///x"])
def test_other_urls_keep_the_default_opener(url: str) -> None:
    assert ax._opener_for(url) is ax._OPENER


def test_the_direct_opener_has_no_proxy_handler_even_with_proxy_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty ProxyHandler registers nothing, and it stops build_opener adding the default."""
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    for candidate in (opener, ax._DIRECT_OPENER):
        handlers = getattr(candidate, "handlers", None)
        assert isinstance(handlers, list) and handlers
        assert not [h for h in handlers if isinstance(h, urllib.request.ProxyHandler)]


def test_a_loopback_request_ignores_a_configured_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default opener now points at a dead proxy. The loopback request must not use it."""
    dead_proxy = {"http": "http://127.0.0.1:9"}
    monkeypatch.setattr(
        ax, "_OPENER", urllib.request.build_opener(urllib.request.ProxyHandler(dead_proxy))
    )
    with _serve(200, b"{}") as base:
        reply = ax.send("GET", f"{base}/x", {}, b"")

    assert reply.status == 200


def test_a_remote_request_still_goes_through_the_default_opener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeOpener()
    monkeypatch.setattr(ax, "_OPENER", fake)

    with pytest.raises(ax.InputError, match="unreachable"):
        ax.send("GET", "https://api.example.test/x", {}, b"")

    assert fake.used == 1


# Size cap -------------------------------------------------------------------


def test_a_body_at_the_cap_is_read_in_full(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ax, "MAX_BODY_BYTES", 100)
    with _serve(200, b"x" * 100) as base:
        reply = ax.send("GET", f"{base}/x", {}, b"")

    assert reply.status == 200 and len(reply.body) == 100


def test_a_body_over_the_cap_is_unverifiable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ax, "MAX_BODY_BYTES", 100)
    with _serve(200, b"x" * 101) as base, pytest.raises(ax.InputError, match="byte cap"):
        ax.send("GET", f"{base}/x", {}, b"")


def test_an_error_status_body_over_the_cap_is_also_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ax, "MAX_BODY_BYTES", 100)
    with _serve(500, b"y" * 5000) as base, pytest.raises(ax.InputError, match="byte cap"):
        ax.send("GET", f"{base}/x", {}, b"")


def test_a_body_spanning_several_chunks_is_joined_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ax, "_CHUNK_BYTES", 7)
    payload = bytes(range(65, 91)) * 3
    with _serve(200, payload) as base:
        assert ax.send("GET", f"{base}/x", {}, b"").body == payload


def test_an_empty_body_is_an_empty_reply() -> None:
    with _serve(204, b"") as base:
        assert ax.send("GET", f"{base}/x", {}, b"") == ax.Reply(204, b"")


def test_the_cap_ends_the_run_with_exit_two(
    write_doc: WriteDoc, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ax, "MAX_BODY_BYTES", 10)
    doc = write_doc("d.md", GOOD_DOC)
    with _serve(200, b"z" * 50) as base:
        code = ax.main(["run", str(doc), "--base-url", base])

    assert code == ax.EXIT_UNVERIFIABLE
    assert "UNVERIFIED" in capsys.readouterr().out


# Vacuous lint ---------------------------------------------------------------


def test_lint_of_a_document_with_no_examples_is_unverifiable(
    write_doc: WriteDoc, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = write_doc("d.md", "# Title\n\nJust prose.\n")

    code = ax.main(["lint", str(doc)])

    assert code == ax.EXIT_UNVERIFIABLE
    out = capsys.readouterr().out
    assert "UNVERIFIED" in out and "no examples" in out


def test_lint_of_an_empty_file_is_unverifiable(write_doc: WriteDoc) -> None:
    assert ax.main(["lint", str(write_doc("d.md", ""))]) == ax.EXIT_UNVERIFIABLE


def test_lint_of_several_documents_with_no_examples_is_unverifiable(write_doc: WriteDoc) -> None:
    docs = [str(write_doc(f"{n}.md", "prose\n")) for n in ("a", "b")]

    assert ax.main(["lint", *docs]) == ax.EXIT_UNVERIFIABLE


def test_lint_with_findings_but_no_parsed_example_still_reports_the_findings(
    write_doc: WriteDoc,
) -> None:
    """A broken request is a finding, not a vacuous pass: exit 1, not 2."""
    doc = write_doc("d.md", "```http example=a expect=200\nGET @evil.example/x\n```\n")

    assert ax.main(["lint", str(doc)]) == ax.EXIT_FINDINGS


def test_lint_passes_when_one_document_holds_an_example(write_doc: WriteDoc) -> None:
    docs = [write_doc("empty.md", "prose\n"), write_doc("good.md", GOOD_DOC)]

    assert ax.main(["lint", *(str(d) for d in docs)]) == ax.EXIT_OK


# Join bound of the request deadline (issue #8031). Three tests in test_deadlines.py once read
# a clock around a real socket, and a loaded runner can stretch that clock with correct code. The
# checks below hold the same behavior as a recorded argument: the worker thread is joined with
# REQUEST_DEADLINE_SECONDS, not with no limit and not with a longer one. The worker never runs, so
# no socket opens and no time passes.


def _threads_that_never_finish(joins: list[float | None]) -> SimpleNamespace:
    """Build a `threading` stand-in whose worker never runs and records each join timeout.

    Args:
        joins: The list that receives the timeout of each `join` call.

    Returns:
        A namespace with a `Thread` class in place of `threading.Thread`.
    """

    class Worker:
        def __init__(self, target: Callable[[], None], *, daemon: bool) -> None:
            self.target = target
            self.daemon = daemon
            self.started = False

        def start(self) -> None:
            self.started = True

        @staticmethod
        def join(timeout: float | None = None) -> None:
            joins.append(timeout)

    return SimpleNamespace(Thread=Worker)


def _assert_the_join_is_bounded(
    within_deadline: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = within_deadline.__globals__
    joins: list[float | None] = []
    monkeypatch.setitem(scope, "REQUEST_DEADLINE_SECONDS", _DEADLINE)
    monkeypatch.setitem(scope, "threading", _threads_that_never_finish(joins))
    with pytest.raises(scope["InputError"], match="slower than"):
        within_deadline(lambda: scope["Reply"](200, b""), "http://x/")

    require(
        joins == [_DEADLINE],
        f"the worker was joined with {joins}, expected [{_DEADLINE}] (REQUEST_DEADLINE_SECONDS)",
    )


def _rebuilt_within_deadline(old: str, new: str) -> types.FunctionType:
    rebuilt = mutant_of(ax, "_within_deadline", old, new)
    if not isinstance(rebuilt, types.FunctionType):
        pytest.fail("_within_deadline is not a function in the rebuilt source")
    return rebuilt


def test_the_worker_is_joined_with_the_request_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    _assert_the_join_is_bounded(vars(ax)["_within_deadline"], monkeypatch)


@pytest.mark.parametrize(
    "new_join",
    ["worker.join()", "worker.join(REQUEST_DEADLINE_SECONDS * 100)"],
    ids=["no-limit", "limit-one-hundred-times-longer"],
)
def test_the_join_check_fails_when_the_join_bound_is_wrong(
    monkeypatch: pytest.MonkeyPatch, new_join: str
) -> None:
    """Negative control: the same check on a copy that joins with another limit."""
    unbounded = _rebuilt_within_deadline("worker.join(REQUEST_DEADLINE_SECONDS)", new_join)

    with pytest.raises(AssertionError, match="the worker was joined with"):
        _assert_the_join_is_bounded(unbounded, monkeypatch)
