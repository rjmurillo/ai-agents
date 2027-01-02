"""The fake GitHub as a server: it answers ``gh`` calls on a unix socket and logs each one.

One file gets a row when a call arrives, and the log gets a row with its answer. Both hold the
same ID, so a call that gets no answer is on record too.
"""

from __future__ import annotations

import json
import os
import socketserver
import sys
import threading
import traceback
from contextlib import suppress
from datetime import timedelta
from itertools import count
from typing import TYPE_CHECKING, override

from scripts.factory.loop_proof.agents import clean, hide
from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.store import Item, Store, Value, now

if TYPE_CHECKING:
    from pathlib import Path

SOCKET_NAME = "gh.sock"
#: No call of the proof comes near this size. The real GitHub takes comments up to 65,536 letters.
REQUEST_LIMIT = 400_000


class DefectError(Exception):
    """The fake failed on a call."""

    def __init__(self, row: Item) -> None:
        super().__init__("the fake GitHub failed on this call")
        self.row = row


def receipts(log: Path) -> Path:
    """
    Returns:
        The file beside a log that holds each call at its arrival.
    """
    return log.with_suffix(".received")


def read_call(line: bytes) -> Call:
    """Read a call without its private values.

    A program in the jail can cut a text that it reads here, and a part of a value is not found
    later. So the values go before the store gets the text.

    Returns:
        The call that one line of the client holds.

    Raises:
        ValueError: The line is no call.
    """
    if len(line) > REQUEST_LIMIT:
        message = "the request is too large"
        raise ValueError(message)
    try:
        given = json.loads(line)
        call = Call(given["args"], given["files"], given["branch"])
    except (LookupError, RecursionError, TypeError, ValueError) as exc:
        message = f"the request is no call: {exc!r}"
        raise ValueError(message) from exc
    texts = [*call.args, *call.files, *call.files.values(), call.branch]
    if not all(isinstance(text, str) for text in texts):
        message = "the request holds a value that is no text"
        raise ValueError(message)
    files = {hide(name): hide(text) for name, text in call.files.items()}
    return Call([hide(text) for text in call.args], files, hide(call.branch))


class Handler(socketserver.StreamRequestHandler):
    """Reads one JSON line and writes one JSON answer."""

    server: Server
    #: A client that sends nothing must not hold the end of a run.
    timeout = timedelta(minutes=1).total_seconds()

    @override
    def handle(self) -> None:
        line = b""
        with suppress(OSError):
            line = self.rfile.readline(REQUEST_LIMIT + 1)
        answer = self.server.answer(line)
        with suppress(OSError):  # the client can be gone
            self.wfile.write(answer)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Serves one store. Calls run one at a time, so two writes never mix.

    ``server_close`` waits for each call that still runs.
    """

    daemon_threads = False

    def __init__(self, folder: Path, store: Store, log: Path) -> None:
        (folder / SOCKET_NAME).unlink(missing_ok=True)
        # A unix socket path holds at most 107 bytes. The open folder gives a short one.
        handle = os.open(folder, os.O_PATH)
        try:
            super().__init__(f"/proc/self/fd/{handle}/{SOCKET_NAME}", Handler)
        finally:
            os.close(handle)
        self.gh = Gh(store)
        self.log = log
        self.lock = threading.Lock()
        self.log_lock = threading.Lock()
        self.numbers = count(1)

    def _write(self, path: Path, row: Item) -> None:
        text = json.dumps(clean({"at": now(), **row}))
        with self.log_lock, path.open("a", encoding="utf-8") as handle:
            handle.write(f"{text}\n")

    @override
    def handle_error(self, request: Value, client_address: Value) -> None:
        """Log a defect of the fake. The caller gets no answer, so it cannot read as one."""
        row: Item = {"defect": traceback.format_exc()}
        error = sys.exception()
        if isinstance(error, DefectError):
            row |= error.row
        self._write(self.log, row)

    def answer(self, line: bytes) -> bytes:
        """
        Returns:
            The answer to one line of the client.

        Raises:
            DefectError: The fake failed.
        """
        number = next(self.numbers)
        try:
            call = read_call(line)
        except ValueError as exc:
            row: Item = {"id": number, "args": [], "code": 1, "stderr": "", "unread": str(exc)}
            self._write(self.log, row)
            return self._reply(1, "", f"gh: {exc}\n")
        row = {"id": number, "args": call.args, "files": call.files}
        self._write(receipts(self.log), row)
        with self.lock:
            try:
                code, out, err = self.gh.run(call)
                self.gh.store.save()
            except Exception as exc:
                raise DefectError(row) from exc
        end = {"code": code, "stderr": err, "stdout": hide(out)[:2000]}
        self._write(self.log, {**row, **end})
        return self._reply(code, out, err, Options.jq(call.args) if code == 0 and out else None)

    @staticmethod
    def _reply(code: int, out: str, err: str, jq: str | None = None) -> bytes:
        return json.dumps({"code": code, "stdout": out, "stderr": err, "jq": jq}).encode()
