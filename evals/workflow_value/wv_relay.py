"""The egress relay of a run jail (ADR-132 rule 4.1).

The run jail has its own network namespace and no resolver. Its one route out is this relay:
the harness listens on a Unix socket in a run-private folder outside the jail root, and
opens one TCP connection to the registered provider endpoint for each connection it accepts.
One relay serves one destination. It carries bytes only, so the endpoint must be plain
`http`. A start check refuses an `https` endpoint.

The jail mounts the folder read-only at `JAIL_DIR`. The in-jail launcher
(`wv_relay_launcher.py`, copied into the folder) listens on `127.0.0.1:IN_JAIL_PORT` and
carries each connection to the socket. The provider URL that the arm receives is
`plan.url`, which names that port and keeps the path of the registered endpoint.

Usage in the runner: `plan(endpoint, python)` builds the folder and the URL, `wv_arms.jail`
wraps the launch, and `wv_run_exec.execute` holds `serve(plan)` open for the run.
"""

from __future__ import annotations

import contextlib
import ipaddress
import os
import socket
import tempfile
import threading
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urlsplit

from . import wv_jail
from . import wv_relay_launcher as launcher
from .wv_types import HarnessError

if TYPE_CHECKING:
    from collections.abc import Generator

JAIL_DIR = wv_jail.RELAY_JAIL_DIR
SOCKET_NAME = "relay.sock"
LAUNCHER_NAME = "launcher.py"
IN_JAIL_PORT = 18319
# The relay lives for one run, and the longest run limit in the protocol is 1,800 seconds.
RELAY_IDLE_SECONDS = 7200
ENDPOINT_ENV = "ANTHROPIC_BASE_URL"
STOP_JOIN_SECONDS = 5.0


class Target(NamedTuple):
    """The provider endpoint split into the parts the relay needs."""

    host: str
    port: int
    path: str


class RelayPlan(NamedTuple):
    """One run's relay: its private folder, its one destination, and the URL the arm gets."""

    folder: Path
    host: str
    port: int
    python: str
    url: str

    def prefix(self) -> list[str]:
        """Return the in-jail command words that start the launcher.

        Returns:
            The interpreter, the launcher, its options, and the `--` that ends them.
        """
        return [
            self.python, "-I", f"{JAIL_DIR}/{LAUNCHER_NAME}",
            "--socket", f"{JAIL_DIR}/{SOCKET_NAME}",
            "--port", str(IN_JAIL_PORT),
            "--idle", str(RELAY_IDLE_SECONDS),
            "--",
        ]  # fmt: skip


def is_loopback(host: str) -> bool:
    """Tell whether a host name is `localhost` or a loopback IP literal.

    No name is resolved. The relay dials numeric loopback addresses for `localhost`.

    Returns:
        True for `localhost`, an address in 127.0.0.0/8, and `::1`.
    """
    try:
        return host.lower() == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def parse_endpoint(endpoint: str) -> Target:
    """Split the provider endpoint, and refuse one that the relay cannot carry.

    Returns:
        The host, the port (80 when the URL names none), and the path with no trailing slash.

    Raises:
        HarnessError: When the scheme is not `http`, the URL names no host, or the host is not
            a loopback address. The hop from the relay to the endpoint is plain `http` and
            carries the provider token, so it must not cross a network.
    """
    parts = urlsplit(endpoint)
    if parts.scheme != "http":
        msg = (
            f"the provider endpoint must be plain http, because the egress relay carries "
            f"bytes and no TLS; {ENDPOINT_ENV} is {endpoint!r}"
        )
        raise HarnessError(msg)
    try:
        port = parts.port or 80
    except ValueError as exc:
        msg = f"{ENDPOINT_ENV} has a bad port: {endpoint!r}"
        raise HarnessError(msg) from exc
    if not parts.hostname:
        msg = f"{ENDPOINT_ENV} names no host: {endpoint!r}"
        raise HarnessError(msg)
    if not is_loopback(parts.hostname):
        msg = (
            f"the provider endpoint must be on a loopback address, because the hop is plain "
            f"http and carries the provider token; {ENDPOINT_ENV} is {endpoint!r}"
        )
        raise HarnessError(msg)
    return Target(parts.hostname, port, parts.path.rstrip("/"))


def endpoint_errors(environ: dict[str, str] | None = None) -> list[str]:
    """Check the registered endpoint for the start checks. An unset endpoint reports later.

    Returns:
        One line when the endpoint is set and the relay cannot carry it, else no line.
    """
    env = environ if environ is not None else os.environ
    endpoint = env.get(ENDPOINT_ENV, "").rstrip("/")
    if not endpoint:
        return []
    try:
        parse_endpoint(endpoint)
    except HarnessError as exc:
        return [str(exc)]
    return []


def plan(endpoint: str, python: str) -> RelayPlan:
    """Make the private folder of one run and return its relay plan.

    The folder holds a copy of the launcher, so the jail needs no path to this repository.
    The server starts later, in `serve`.

    Returns:
        The plan.
    """
    target = parse_endpoint(endpoint)
    folder = Path(tempfile.mkdtemp(prefix="wv-relay-"))
    source = Path(launcher.__file__).read_text(encoding="utf-8")
    copy = folder / LAUNCHER_NAME
    copy.write_text(source, encoding="utf-8")
    copy.chmod(0o444)
    url = f"http://{launcher.LOOPBACK}:{IN_JAIL_PORT}{target.path}"
    return RelayPlan(folder, target.host, target.port, python, url)


def discard(relay: RelayPlan) -> None:
    """Delete the folder of a plan that no `serve` will open."""
    _remove(relay.folder)


def bind_unix(folder: Path, name: str, backlog: int) -> socket.socket:
    """Bind a Unix socket `name` in `folder`, whatever the length of the folder path.

    A Unix socket path over 108 bytes fails, and sandbox folders are deep. The bind goes
    through `/proc/self/fd` of an open folder, which is short. The forge server uses it too.

    Returns:
        The listening socket.

    Raises:
        OSError: When the bind or the listen fails. The socket is closed first.
    """
    descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.bind(f"/proc/self/fd/{descriptor}/{name}")
            sock.listen(backlog)
        except OSError:
            sock.close()
            raise
        return sock
    finally:
        os.close(descriptor)


def listen_in(folder: Path) -> socket.socket:
    """Bind the relay socket in `folder`.

    Returns:
        The listening socket.
    """
    return bind_unix(folder, SOCKET_NAME, launcher.MAX_CONNECTIONS)


def _dial(host: str, port: int) -> socket.socket:
    if host == "localhost":
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=launcher.CONNECT_TIMEOUT)
        except OSError:
            host = "::1"
    return socket.create_connection((host, port), timeout=launcher.CONNECT_TIMEOUT)


def _remove(folder: Path) -> None:
    """Delete the files of the relay folder and the folder, with no recursive delete."""
    for name in (SOCKET_NAME, LAUNCHER_NAME):
        with contextlib.suppress(FileNotFoundError):
            (folder / name).unlink()
    with contextlib.suppress(OSError):
        folder.rmdir()


@contextlib.contextmanager
def serve(relay: RelayPlan | None) -> Generator[None, None, None]:
    """Hold the relay of one run open, then close it and delete its folder.

    A launch with no relay (`None`) has no way out of its jail, and this does nothing.

    Raises:
        OSError: When the socket cannot be bound. The folder is deleted first.
    """
    if relay is None:
        yield
        return
    try:
        listener = listen_in(relay.folder)
    except OSError:
        _remove(relay.folder)
        raise
    stop = threading.Event()
    args = (listener, lambda: _dial(relay.host, relay.port), RELAY_IDLE_SECONDS, stop)
    thread = threading.Thread(target=launcher.accept_loop, args=args, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        listener.close()
        thread.join(STOP_JOIN_SECONDS)
        _remove(relay.folder)
