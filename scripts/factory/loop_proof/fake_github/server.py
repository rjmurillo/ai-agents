"""The fake GitHub as a server: it answers ``gh`` calls on a unix socket and logs each one."""

from __future__ import annotations

import json
import os
import socketserver
import threading
import traceback
from typing import TYPE_CHECKING, override

from scripts.factory.loop_proof.fake_github.cli import Call, Gh, Options
from scripts.factory.loop_proof.fake_github.store import Store, Value, now

if TYPE_CHECKING:
    from pathlib import Path

SOCKET_NAME = "gh.sock"


class Handler(socketserver.StreamRequestHandler):
    """Reads one JSON line and writes one JSON answer."""

    server: Server

    def handle(self) -> None:
        self.wfile.write(self.server.answer(self.rfile.readline()))


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Serves one store. Calls run one at a time, so two writes never mix."""

    daemon_threads = True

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

    @override
    def handle_error(self, request: Value, client_address: Value) -> None:
        """Log a defect of the fake. The caller gets no answer, so it cannot read as one."""
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"at": now(), "defect": traceback.format_exc()}) + "\n")

    def answer(self, line: bytes) -> bytes:
        given = json.loads(line)
        with self.lock:
            code, out, err = self.gh.run(Call(given["args"], given["files"], given["branch"]))
            self.gh.store.save()
            row = {"at": now(), "args": given["args"], "files": given["files"], "code": code}
            with self.log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({**row, "stderr": err, "stdout": out[:2000]}) + "\n")
        jq = Options.jq(given["args"]) if code == 0 and out else None
        return json.dumps({"code": code, "stdout": out, "stderr": err, "jq": jq}).encode()
