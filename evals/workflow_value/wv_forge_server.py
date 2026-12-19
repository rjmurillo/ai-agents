# taste-lint: ignore file-size, one server that carries the stand-in forge calls on the host.
"""The stand-in forge as a server on the host (ADR-132 rule 4.2).

The record of the forge (`state/log.jsonl`, `state/store.json`, the CI cache) and the programs
that write it stay out of the reach of the run. The harness starts this server for one run and
stops it after the run. It accepts on a Unix socket in a run-private folder, which the jail
mounts read-only at `JAIL_DIR`. The in-jail `gh` (`forge/gh_client.py`) sends each call here.

The server does not read `work/`. It never opens a path that the run named: the client sends the
text of the files a call may read. One request is one connection: the client sends one JSON
document and closes its write side, and the server answers with one JSON document. Each call
runs in its own process (`wv_forge_entry`), so a call cannot leave state in the server.

Every socket operation has a time limit, a request has a size bound, and at most
`MAX_CONNECTIONS` calls run at once.

When `serve` ends, no call outlives it. It stops accepting, waits `DRAIN_SECONDS` for the entry
processes in flight, then kills and reaps the rest (`forge.runner.Live`), and only then deletes
the folder. A call that was still running could write `state/` after the observer read it. The
server counts its calls by outcome in `ForgePlan.tally` and prints one line to standard error
at the end when a call was refused, failed, or killed. `plan` makes the `Live` and the `Tally`
of each plan, so a plan is a tuple of its folder, its sandbox, and these two live objects.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_forge_entry, wv_jail, wv_relay
from .forge import gh_client, gh_stub_store, proc, supervise
from .forge.runner import Live, RunClosedError, Start
from .wv_types import HarnessError

if TYPE_CHECKING:
    import socket
    from collections.abc import Generator

    from .wv_types import Doc

REPO = Path(__file__).resolve().parents[2]
JAIL_DIR = wv_jail.FORGE_JAIL_DIR
SOCKET_NAME = "forge.sock"
MAX_REQUEST = gh_client.MAX_REQUEST
MAX_REPLY = gh_client.MAX_REPLY
IO_SECONDS = 30.0
CALL_SECONDS = 300
CHECK_SECONDS = 60
MAX_CONNECTIONS = 8
ACCEPT_POLL_SECONDS = 0.5
STOP_JOIN_SECONDS = 5.0
DRAIN_SECONDS = 10.0
# What `serve` waits for the accept loop, which drains the calls and joins its workers.
STOP_BOUND_SECONDS = ACCEPT_POLL_SECONDS + DRAIN_SECONDS + 2 * STOP_JOIN_SECONDS
CHUNK = 1 << 16
FAILED = 1
SERVER_ERROR = "server_error"


class Tally:
    """The count of calls by outcome. A worker thread records, and `serve` reads at the end."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._served = 0
        self._refused = 0
        self._failed = 0
        self._killed = 0

    @property
    def served(self) -> int:
        """The calls the stub answered."""
        return self._served

    @property
    def refused(self) -> int:
        """The calls the stub refused."""
        return self._refused

    @property
    def failed(self) -> int:
        """The calls that failed in the server."""
        return self._failed

    @property
    def killed(self) -> int:
        """The calls still running at stop, which `serve` killed."""
        return self._killed

    def record(self, reply: Doc) -> None:
        """Count one reply: refused by the stub, failed in the server, or served.

        The reply to the start check (`ok`) is not a call and is not counted.
        """
        if "ok" in reply:
            return
        with self._lock:
            if reply.get(SERVER_ERROR):
                self._failed += 1
            elif reply.get("code") == gh_stub_store.REFUSED_CODE:
                self._refused += 1
            else:
                self._served += 1

    def record_killed(self, count: int) -> None:
        """Count the calls that `serve` killed because they were still running at stop."""
        with self._lock:
            self._killed += count

    def line(self) -> str | None:
        """Describe the calls that did not go well.

        Returns:
            One line, or None when no call was refused, failed, or killed.
        """
        with self._lock:
            if not (self._refused or self._failed or self._killed):
                return None
            total = self._served + self._refused + self._failed
            return (
                f"forge server: {total} calls, {self._refused} refused, {self._failed} failed, "
                f"{self._killed} still running at stop and killed"
            )


class ForgePlan(NamedTuple):
    """What one run's forge server needs: its folder, the sandbox, and the check jail binds.

    `calls` holds the entry processes in flight, and `tally` counts the calls by outcome. Both are
    mutable objects that `plan` makes new for each plan. Compare plans by identity, not by value.
    """

    folder: Path
    root: Path
    python: str
    binds: tuple[Path, ...]
    calls: Live
    tally: Tally


def plan(root: Path, python: str, binds: list[Path]) -> ForgePlan:
    """Make the private folder of one run and return its plan.

    Returns:
        The plan. `serve` opens the socket and deletes the folder.
    """
    return ForgePlan(
        Path(tempfile.mkdtemp(prefix="wv-forge-")), root, python, tuple(binds), Live(), Tally()
    )


def discard(forge: ForgePlan) -> None:
    """Delete the folder of a plan that no `serve` will open."""
    _remove(forge.folder)


def _remove(folder: Path) -> None:
    """Delete the socket and the folder, with no recursive delete."""
    with contextlib.suppress(FileNotFoundError):
        (folder / SOCKET_NAME).unlink()
    with contextlib.suppress(OSError):
        folder.rmdir()


def _env(forge: ForgePlan) -> dict[str, str]:
    """Return the fixed environment of one served call. It holds no provider key.

    Returns:
        The environment variables by name.
    """
    return {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        wv_forge_entry.ROOT_ENV: str(forge.root),
        wv_forge_entry.BINDS_ENV: json.dumps([str(path) for path in forge.binds]),
    }


def entry_argv(forge: ForgePlan, *extra: str) -> list[str]:
    """Build the command of one served call: the entry, run under the supervisor.

    The supervisor (`forge/supervise.py`) is a child subreaper. It kills and reaps every
    process that the call leaves, also one that left the process group of the call.

    Returns:
        The argv, from the interpreter.
    """
    entry = [forge.python, "-I", "-c", wv_forge_entry.ENTRY, str(REPO), *extra]
    return [forge.python, "-I", "-c", supervise.SUPERVISOR, str(REPO), "--", *entry]


# The reply for a failure of the server, which is not a failure of the call. `SERVER_ERROR` marks
# it, so the tally counts it as failed.
def _error(text: str) -> Doc:
    return {"stdout": "", "stderr": f"gh stub: {text}\n", "code": FAILED, SERVER_ERROR: True}


def _ended_badly(forge: ForgePlan, done: proc.CommandResult) -> Doc | None:
    """Explain a call that timed out, failed, or was ended by the stop of the server.

    Returns:
        The error reply, or None when the process ended with exit code 0.
    """
    if not (proc.timed_out(done) or done.returncode != 0):
        return None
    if forge.calls.closed:
        return _error("the forge server stopped before the call finished")
    return _error(_failure_text(done))


def _failure_text(done: proc.CommandResult) -> str:
    """Say why a finished entry process gave no reply.

    Returns:
        The time limit text for a timeout, else the tail of the standard error.
    """
    if proc.timed_out(done):
        return f"the call did not finish in {CALL_SECONDS}s"
    return f"the forge call failed: {done.stderr.strip()[-300:]}"


def run_call(forge: ForgePlan, request: str) -> Doc:
    """Run one request in its own process and return the reply.

    Returns:
        The reply of the entry, or an error reply when the process failed, timed out, or
        answered with something that is not a JSON object.
    """
    try:
        done = proc.run_live(
            entry_argv(forge),
            Start(forge.folder, _env(forge), None, request, forge.calls),
            limit=CALL_SECONDS,
        )
    except RunClosedError:
        return _error("the forge server is stopping")
    failed = _ended_badly(forge, done)
    if failed is not None:
        return failed
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        return _error("the forge call gave no reply")
    if not isinstance(reply, dict) or len(done.stdout) > MAX_REPLY:
        return _error("the forge call gave an unusable reply")
    return reply


def _read_request(conn: socket.socket) -> str | None:
    """Read the request to its end, within the size bound and the time limit.

    Returns:
        The request text, or None when it is too large.
    """
    parts: list[bytes] = []
    size = 0
    while chunk := conn.recv(CHUNK):
        size += len(chunk)
        if size > MAX_REQUEST:
            return None
        parts.append(chunk)
    return b"".join(parts).decode("utf-8", errors="replace")


def _answer(forge: ForgePlan, text: str) -> Doc:
    try:
        ping = json.loads(text).get("ping")
    except (ValueError, AttributeError):
        return _error("the request is not a JSON object")
    if ping:
        try:
            done = proc.run_live(
                entry_argv(forge, wv_forge_entry.CHECK_FLAG),
                Start(forge.folder, _env(forge), None, "", forge.calls),
                limit=CHECK_SECONDS,
            )
        except RunClosedError:
            return {"ok": False}
        return {"ok": done.returncode == 0 and done.stdout.strip() == "ok"}
    return run_call(forge, text)


def _handle(conn: socket.socket, forge: ForgePlan, slots: threading.BoundedSemaphore) -> None:
    """Answer one connection, then close it. A failure of the socket drops the connection."""
    try:
        with contextlib.suppress(OSError, ValueError):
            conn.settimeout(IO_SECONDS)
            text = _read_request(conn)
            reply = _answer(forge, text) if text is not None else _error("the request is too large")
            forge.tally.record(reply)
            conn.sendall(json.dumps(reply).encode("utf-8"))
    finally:
        conn.close()
        slots.release()


def accept_loop(listener: socket.socket, forge: ForgePlan, stop: threading.Event) -> None:
    """Accept calls until `stop` is set or the listener fails, then end every call in flight."""
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    listener.settimeout(ACCEPT_POLL_SECONDS)
    workers: list[threading.Thread] = []
    while not stop.is_set():
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            continue
        except OSError:
            break
        if not slots.acquire(blocking=False):
            conn.close()
            forge.tally.record(_error("the server is at its connection limit"))
            continue
        worker = threading.Thread(target=_handle, args=(conn, forge, slots), daemon=True)
        worker.start()
        workers.append(worker)
        workers = [w for w in workers if w.is_alive()]
    forge.tally.record_killed(forge.calls.close(DRAIN_SECONDS))
    deadline = time.monotonic() + STOP_JOIN_SECONDS
    for worker in workers:
        worker.join(max(0.0, deadline - time.monotonic()))


def check_ready(forge: ForgePlan) -> None:
    """Ask the server for a reply and the entry for a self check.

    Raises:
        HarnessError: When the server does not answer, or the entry cannot serve.
    """
    descriptor = os.open(forge.folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        reply = gh_client.call(f"/proc/self/fd/{descriptor}/{SOCKET_NAME}", {"ping": True})
    except gh_client.ClientError as exc:
        msg = f"the forge server does not answer: {exc}"
        raise HarnessError(msg) from exc
    finally:
        os.close(descriptor)
    if reply.get("ok") is not True:
        msg = f"the forge server cannot serve a call: {reply}"
        raise HarnessError(msg)


@contextlib.contextmanager
def serve(forge: ForgePlan | None) -> Generator[None, None, None]:
    """Hold the forge server of one run open, then close it and delete its folder.

    A launch with no forge plan (`None`) has no forge, and this does nothing. When the server
    does not pass its start check, `check_ready` raises `HarnessError` and the error passes
    up. The folder is deleted first, so the run does not start.

    Raises:
        OSError: When the socket cannot be bound. The folder is deleted first.
    """
    if forge is None:
        yield
        return
    try:
        listener = wv_relay.bind_unix(forge.folder, SOCKET_NAME, MAX_CONNECTIONS)
    except OSError:
        _remove(forge.folder)
        raise
    stop = threading.Event()
    thread = threading.Thread(target=accept_loop, args=(listener, forge, stop), daemon=True)
    thread.start()
    try:
        check_ready(forge)
        yield
    finally:
        stop.set()
        listener.close()
        thread.join(STOP_BOUND_SECONDS)
        forge.tally.record_killed(forge.calls.close(0.0))
        _remove(forge.folder)
        summary = forge.tally.line()
        if summary:
            print(summary, file=sys.stderr)
