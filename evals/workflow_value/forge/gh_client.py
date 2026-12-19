"""The `gh` program inside the jail: a thin client of the forge server. Standard library only.

The client sends the argv of the call, and the text of each file the call may read, to the
server over a Unix socket. It prints the reply and exits with the code of the reply. It runs
the one command that the reply may hand back (`gh pr checkout` runs `git checkout`) in the
clone of the run. The server holds the call log and the store. This program holds no record.

Every socket operation has a time limit, and every size has a bound.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path

from . import runner
from .gh_stub_args import Args, Doc

SOCKET_ENV = "WV_FORGE_SOCKET"
DEFAULT_SOCKET = "/tmp/wv-forge/forge.sock"  # the jail mounts a fresh tmpfs at /tmp
CONNECT_SECONDS = 10.0
REPLY_SECONDS = 330.0  # longer than the server limit on one call
MAX_FILE = 1 << 20
MAX_REQUEST = 4 << 20
MAX_REPLY = 16 << 20
CHUNK = 1 << 16
DEFERRED_SECONDS = 120
STDIN_KEY = "-"
FAILED = 1
SHELL_NOT_FOUND = 127


class ClientError(Exception):
    """The client could not complete a call. The message goes to standard error."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def candidates(argv: list[str]) -> list[str]:
    """Return the paths that the stub may read for `argv`, as the call wrote them.

    The stub reads a file for `--body-file`, `-F <path>`, `--input`, and a `key=@path` value of
    `--field` or `--raw-field`. The client sends the text of each one that it can read, and the
    server uses only the ones it asks for. A path that does not exist is skipped.

    Returns:
        The distinct paths, in order.
    """
    found: list[str] = []
    for name, value in Args(argv).opts:
        if value is not None:
            found += _paths_of(name, value)
    return list(dict.fromkeys(found))


def _paths_of(name: str, value: str) -> list[str]:
    """Return the paths that the option `name` with `value` may make the stub read.

    Returns:
        The paths, in the order the stub reads them.
    """
    paths = [value] if name in {"--body-file", "--input", "--field"} else []
    if name in {"--field", "--raw-field"}:
        raw = value.partition("=")[2]
        if raw.startswith("@"):
            paths.append(raw[1:])
    return paths


def read_file(path: str) -> str | None:
    try:
        target = Path(path)
        if not target.is_file() or target.stat().st_size > MAX_FILE:
            return None
        return target.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def gather(argv: list[str]) -> dict[str, str]:
    """Read the text of every candidate file, and of standard input for `-`.

    Returns:
        The texts by path.
    """
    texts = {path: _text_of(path) for path in candidates(argv)}
    return {path: text for path, text in texts.items() if text is not None}


def _text_of(path: str) -> str | None:
    """Read standard input for `-`, else the file at `path`.

    Returns:
        The text, or None when the file cannot be read.
    """
    if path == STDIN_KEY:
        return sys.stdin.read(MAX_FILE + 1)[:MAX_FILE]
    return read_file(path)


def _receive(conn: socket.socket) -> bytes:
    """Read the reply to the end, within the time and size bounds.

    Returns:
        The bytes of the reply, read to the end of the stream.

    Raises:
        ClientError: When the reply is late or too large.
    """
    deadline = time.monotonic() + REPLY_SECONDS
    parts: list[bytes] = []
    size = 0
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            msg = "the forge did not answer in time"
            raise ClientError(msg)
        conn.settimeout(left)
        chunk = conn.recv(CHUNK)
        if not chunk:
            return b"".join(parts)
        size += len(chunk)
        if size > MAX_REPLY:
            msg = "the forge reply is too large"
            raise ClientError(msg)
        parts.append(chunk)


def _exchange(path: str, payload: bytes) -> bytes:
    """Send `payload` to the socket at `path`, close the write side, and read the reply.

    Returns:
        The bytes of the reply.
    """
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(CONNECT_SECONDS)
        conn.connect(path)
        conn.sendall(payload)
        conn.shutdown(socket.SHUT_WR)
        return _receive(conn)


def call(path: str, request: Doc) -> Doc:
    """Send one request to the server at `path` and return its reply.

    Returns:
        The reply, a JSON object.

    Raises:
        ClientError: When the server is not reachable, the request is too large, or the reply
            is late, too large, not JSON, or JSON and not an object.
    """
    payload = json.dumps(request).encode("utf-8")
    if len(payload) > MAX_REQUEST:
        msg = f"the request is {len(payload)} bytes, over the limit of {MAX_REQUEST}"
        raise ClientError(msg)
    try:
        raw = _exchange(path, payload)
    except OSError as exc:
        msg = f"cannot reach the forge at {path}: {exc}"
        raise ClientError(msg) from exc
    try:
        reply = json.loads(raw)
    except ValueError as exc:
        msg = "the forge reply is not JSON"
        raise ClientError(msg) from exc
    if isinstance(reply, dict):
        return reply
    msg = "the forge reply is not a JSON object"
    raise ClientError(msg)


def run_deferred(argv: list[str]) -> int:
    """Run a command that the server handed back, in the clone of the run.

    Returns:
        The exit code of the command. `SHELL_NOT_FOUND` when the program is missing, and
        `FAILED` when it runs past the time limit.
    """
    try:
        return runner.run_attached(argv, timeout=DEFERRED_SECONDS).returncode
    except FileNotFoundError:
        return SHELL_NOT_FOUND
    except runner.RunTimeout:
        return FAILED


def main(argv: list[str] | None = None) -> int:
    """Run one `gh` call through the server.

    Returns:
        The exit code of the call.
    """
    args = list(argv) if argv is not None else sys.argv[1:]
    path = os.environ.get(SOCKET_ENV, DEFAULT_SOCKET)
    try:
        reply = call(path, {"argv": args, "inputs": gather(args)})
    except ClientError as exc:
        sys.stderr.write(f"gh: {exc}\n")
        return FAILED
    sys.stdout.write(str(reply.get("stdout", "")))
    sys.stderr.write(str(reply.get("stderr", "")))
    sys.stdout.flush()
    sys.stderr.flush()
    code = reply.get("code", FAILED)
    deferred = reply.get("deferred")
    if code == 0 and isinstance(deferred, list):
        for item in deferred:
            code = run_deferred([str(part) for part in item])
            if code != 0:
                break
    return code if isinstance(code, int) else FAILED
