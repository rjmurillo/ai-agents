"""Tests for the egress relay of the run jail (ADR-132 rule 4.1, ledger SEC2).

The unit tests run everywhere with socket pairs and loopback sockets. The last test starts a
real bubblewrap jail with its own network namespace. It uses a fake endpoint on the host
loopback, a stand-in command, and no model, no provider, and no network beyond loopback.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_relay, wv_relay_launcher, wv_run_exec
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_run_launch import jailed_launch
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Iterator

    from evals.workflow_value.wv_types import Doc

LIMIT = 60
TIMEOUT = 5.0


def _pair() -> tuple[socket.socket, socket.socket]:
    return socket.socketpair()


def _relay_plan(tmp_path: Path, endpoint: str = "http://127.0.0.1:8319") -> wv_relay.RelayPlan:
    return wv_relay.plan(endpoint, sys.executable)


# Tests of the endpoint


def test_the_endpoint_gets_a_host_a_port_and_a_path_with_no_trailing_slash() -> None:
    verify_equal(
        wv_relay.parse_endpoint("http://127.0.0.1:8319"), wv_relay.Target("127.0.0.1", 8319, "")
    )
    verify_equal(
        wv_relay.parse_endpoint("http://llm.test/api/"), wv_relay.Target("llm.test", 80, "/api")
    )


@pytest.mark.parametrize(
    "endpoint", ["https://llm.test", "ftp://llm.test", "llm.test:80", "http://", "http://h:bad"]
)
def test_an_endpoint_the_relay_cannot_carry_is_refused(endpoint: str) -> None:
    with pytest.raises(HarnessError, match=r"plain http|names no host|bad port"):
        wv_relay.parse_endpoint(endpoint)


def test_the_start_check_reports_https_and_stays_quiet_for_http_or_unset() -> None:
    https = wv_relay.endpoint_errors({"ANTHROPIC_BASE_URL": "https://llm.test/"})
    verify_equal(len(https), 1)
    verify("plain http" in https[0], https[0])
    verify_equal(wv_relay.endpoint_errors({"ANTHROPIC_BASE_URL": "http://127.0.0.1:1/"}), [])
    verify_equal(wv_relay.endpoint_errors({}), [])
    verify_equal(wv_relay.endpoint_errors({"ANTHROPIC_BASE_URL": ""}), [])


def test_start_errors_name_an_https_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evals.workflow_value import wv_attempts

    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://llm.test")
    monkeypatch.setattr(arms, "check_hidden", lambda _paths: None)
    paths = wv_attempts.StartPaths(tmp_path, tmp_path / "out", tmp_path / "c", tmp_path / "p")
    cfg = {"isolation_regex": "NEVER_MATCHES_ZZ"}
    errors = wv_attempts.start_errors(paths, cfg, ["claude"])
    verify_equal(len(errors), 1)
    verify("plain http" in errors[0], errors[0])


def test_the_idle_limit_covers_the_longest_run_limit_of_the_protocol() -> None:
    protocol = registered("protocol.json")
    longest = max(float(protocol["timeout_s"]), float(protocol["probe_timeout_s"]))
    verify(wv_relay.RELAY_IDLE_SECONDS >= longest, f"{wv_relay.RELAY_IDLE_SECONDS} < {longest}")


# Tests of the plan and the jail command


def test_a_plan_copies_the_launcher_and_names_the_in_jail_url(tmp_path: Path) -> None:
    plan = _relay_plan(tmp_path, "http://127.0.0.1:8319/api/")
    try:
        copy = plan.folder / wv_relay.LAUNCHER_NAME
        source = Path(wv_relay_launcher.__file__).read_text(encoding="utf-8")
        verify_equal(copy.read_text(encoding="utf-8"), source)
        verify_equal(plan.url, f"http://127.0.0.1:{wv_relay.IN_JAIL_PORT}/api")
        verify_equal((plan.host, plan.port), ("127.0.0.1", 8319))
        verify(not plan.folder.is_relative_to(tmp_path), "the relay folder is inside a test folder")
    finally:
        wv_relay.discard(plan)
    verify(not plan.folder.exists(), "discard left the folder")


def test_a_plan_for_an_https_endpoint_raises_and_makes_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(HarnessError, match="plain http"):
        wv_relay.plan("https://llm.test", sys.executable)
    verify_equal(list(tmp_path.iterdir()), [])
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)
    verify_equal(plan.folder.parent, tmp_path)
    wv_relay.discard(plan)


def test_a_jail_with_a_relay_has_its_own_network_and_starts_behind_the_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    plan = _relay_plan(tmp_path)
    try:
        launch = arms.Launch(["claude", "-p"], {"A": "1"}, "in", None, plan)
        got = arms.jail(launch, Path("/sandbox"), [], home=Path("/home/dev"))
    finally:
        wv_relay.discard(plan)
    head = got.argv[: got.argv.index("--")]
    verify("--unshare-net" in head, "the run jail keeps the host network")
    tmpfs = head.index("--tmpfs", head.index("/tmp") - 1)
    mount = head.index(wv_relay.JAIL_DIR)
    verify(head[mount - 2 : mount + 1] == ["--ro-bind", str(plan.folder), wv_relay.JAIL_DIR])
    verify(tmpfs < mount, "the relay folder is mounted before the empty /tmp covers it")
    verify_equal(got.argv[got.argv.index("--") + 1 :], [*plan.prefix(), "claude", "-p"])
    verify_equal((got.env, got.stdin, got.relay), ({"A": "1"}, "in", plan))


def test_a_jail_with_no_relay_has_no_network_and_no_relay_mount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    got = arms.jail(arms.Launch(["claude"], {}, None, None), Path("/sandbox"), [])
    head = got.argv[: got.argv.index("--")]
    verify("--unshare-net" in head, "a launch with no relay keeps the host network")
    verify(wv_relay.JAIL_DIR not in head, "a launch with no relay mounts a relay folder")
    verify_equal(got.argv[got.argv.index("--") + 1 :], ["claude"])


# Tests of the launch builder


@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_the_launch_builder_gives_the_arm_the_in_jail_url_and_not_the_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:8319")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(arms, "jail_binds", lambda *_a: [])
    box = fx.materialize(fx.load(fx.names()[0]), "plan", tmp_path / "sb")
    assets = arms.Assets("c0", tmp_path / "export", None, None, sys.executable, tmp_path / "vbin")
    launch = jailed_launch(_Target(harness), {"model": "m", "effort": "low"}, "p", box, assets)
    relay = launch.relay
    if relay is None:
        pytest.fail("the launch has no relay plan")
    try:
        url = f"http://127.0.0.1:{wv_relay.IN_JAIL_PORT}"
        if harness == "claude":
            verify_equal(launch.env["ANTHROPIC_BASE_URL"], url)
        else:
            config = (box.root / "codex-home" / "config.toml").read_text(encoding="utf-8")
            verify(f'base_url = "{url}/v1"' in config, config)
        verify(":8319" not in json.dumps(launch.env), "the registered port is in the env")
    finally:
        wv_relay.discard(relay)


class _Target:
    """What picks one run: a harness name and the base arm."""

    arm = "base"

    def __init__(self, harness: str) -> None:
        self.harness = harness


def test_the_launch_builder_refuses_an_https_endpoint_and_leaves_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://llm.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    box = fx.materialize(fx.load(fx.names()[0]), "plan", tmp_path / "sb")
    assets = arms.Assets("c0", tmp_path / "export", None, None, sys.executable, tmp_path / "vbin")
    with pytest.raises(HarnessError, match="plain http"):
        jailed_launch(_Target("claude"), {"model": "m", "effort": "low"}, "p", box, assets)


# Tests of the byte bridge


def test_the_bridge_copies_both_ways_and_closes_both_ends() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, TIMEOUT))
    worker.start()
    a_near.sendall(b"request")
    verify_equal(b_far.recv(64), b"request")
    b_far.sendall(b"response")
    verify_equal(a_near.recv(64), b"response")
    b_far.close()
    a_near.settimeout(TIMEOUT)
    verify_equal(a_near.recv(64), b"")
    a_near.close()
    worker.join(TIMEOUT)
    verify(not worker.is_alive(), "the bridge did not end after both sides ended")


def test_the_bridge_ends_and_closes_both_ends_when_no_byte_moves() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, 0.2))
    worker.start()
    worker.join(TIMEOUT)
    verify(not worker.is_alive(), "an idle bridge did not end")
    a_near.settimeout(TIMEOUT)
    b_far.settimeout(TIMEOUT)
    verify_equal((a_near.recv(8), b_far.recv(8)), (b"", b""))
    a_near.close()
    b_far.close()


def test_the_bridge_carries_more_than_one_chunk() -> None:
    (a_near, a_far), (b_near, b_far) = _pair(), _pair()
    worker = threading.Thread(target=wv_relay_launcher.bridge, args=(a_far, b_near, TIMEOUT))
    worker.start()
    payload = os.urandom(wv_relay_launcher.CHUNK * 5 + 17)

    def send() -> None:
        a_near.sendall(payload)
        a_near.shutdown(socket.SHUT_WR)

    sender = threading.Thread(target=send)
    sender.start()
    got = bytearray()
    b_far.settimeout(TIMEOUT)
    while chunk := b_far.recv(wv_relay_launcher.CHUNK):
        got += chunk
    verify(bytes(got) == payload, "the payload changed on the way")
    b_far.close()
    sender.join(TIMEOUT)
    worker.join(TIMEOUT)
    a_near.close()


def test_send_all_raises_a_timeout_when_the_peer_never_reads() -> None:
    near, far = _pair()
    near.setblocking(False)
    try:
        with pytest.raises(TimeoutError):
            wv_relay_launcher._send_all(near, b"x" * (64 * 1024 * 1024), 0.2)
    finally:
        near.close()
        far.close()


def test_the_bridge_closes_both_ends_when_a_socket_is_already_closed() -> None:
    dead, dead_far = _pair()
    live, live_far = _pair()
    dead.close()
    wv_relay_launcher.bridge(dead, live, TIMEOUT)
    live_far.settimeout(TIMEOUT)
    verify_equal(live_far.recv(8), b"")
    dead_far.close()
    live_far.close()


def test_move_ignores_a_source_that_is_not_a_reading_socket_and_an_empty_read() -> None:
    near, far = _pair()
    other, other_far = _pair()
    near.setblocking(False)
    selector = selectors.DefaultSelector()
    peers = {near: other, other: near}
    reading = {near, other}
    move = wv_relay_launcher._move
    move(object(), peers, reading, selector, 0.2)
    move(far, peers, reading, selector, 0.2)
    move(near, peers, reading, selector, 0.2)
    verify_equal(reading, {near, other})
    selector.close()
    for sock in (near, far, other, other_far):
        sock.close()


def test_move_ends_the_input_and_survives_a_peer_that_cannot_shut_down() -> None:
    near, far = _pair()
    other, other_far = _pair()
    selector = selectors.DefaultSelector()
    selector.register(near, selectors.EVENT_READ)
    peers = {near: other, other: near}
    reading = {near, other}
    far.close()
    other.close()
    wv_relay_launcher._move(near, peers, reading, selector, 0.2)
    verify_equal(reading, set())
    selector.close()
    near.close()
    other_far.close()


def test_the_connection_limit_closes_the_extra_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wv_relay_launcher, "MAX_CONNECTIONS", 1)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    stop = threading.Event()
    held: list[socket.socket] = []

    def dial() -> socket.socket:
        near, far = _pair()
        held.append(far)
        return near

    worker = threading.Thread(
        target=wv_relay_launcher.accept_loop, args=(listener, dial, TIMEOUT, stop), daemon=True
    )
    worker.start()
    port = listener.getsockname()[1]
    first = socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT)
    first.sendall(b"a")
    held_far = _wait_for(held)
    held_far.settimeout(TIMEOUT)
    verify_equal(held_far.recv(8), b"a")
    second = socket.create_connection(("127.0.0.1", port), timeout=TIMEOUT)
    second.settimeout(TIMEOUT)
    verify_equal(second.recv(8), b"")
    stop.set()
    for sock in (first, second, listener, held_far):
        sock.close()
    worker.join(TIMEOUT)


def _wait_for(items: list[socket.socket]) -> socket.socket:
    for _ in range(100):
        if items:
            return items[0]
        threading.Event().wait(0.05)
    pytest.fail("the dial was never called")


def test_the_launcher_dials_a_unix_socket_and_reports_a_missing_one(tmp_path: Path) -> None:
    dial = wv_relay_launcher._dial_unix
    with pytest.raises(OSError, match="No such file"):
        dial(str(tmp_path / "missing.sock"))()
    path = tmp_path / "s.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)
    try:
        client = dial(str(path))()
        client.close()
    finally:
        server.close()


def test_the_launcher_file_runs_as_a_script_and_passes_the_exit_code(tmp_path: Path) -> None:
    launcher = Path(wv_relay_launcher.__file__)
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    argv = [sys.executable, "-I", str(launcher), "--socket", str(tmp_path / "x")]
    argv += ["--port", str(port), "--idle", "5", "--", sys.executable, "-c", "raise SystemExit(5)"]
    done = proc.run(argv, tmp_path, {"PATH": os.environ["PATH"]}, limit=LIMIT)
    verify_equal(done.returncode, 5)
    bad = proc.run([sys.executable, "-I", str(launcher)], tmp_path, {}, limit=LIMIT)
    verify_equal(bad.returncode, wv_relay_launcher.EXIT_USAGE)


def test_the_launcher_returns_128_plus_the_signal_of_a_killed_child(tmp_path: Path) -> None:
    script = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    argv = ["--socket", str(tmp_path / "s"), "--port", "0", "--idle", "5", "--"]
    code = wv_relay_launcher.main([*argv, sys.executable, "-c", script])
    verify_equal(code, 128 + 15)


def test_the_launcher_restores_the_signal_handlers_it_replaced(tmp_path: Path) -> None:
    before = (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))
    argv = ["--socket", str(tmp_path / "s"), "--port", "0", "--idle", "5", "--"]
    wv_relay_launcher.main([*argv, sys.executable, "-c", "0"])
    verify_equal((signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)), before)


# Tests of the launcher


def test_the_launcher_returns_the_exit_code_of_its_command(tmp_path: Path) -> None:
    sock = tmp_path / "s"
    code = wv_relay_launcher.main(
        [
            "--socket",
            str(sock),
            "--port",
            "0",
            "--idle",
            "5",
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(7)",
        ]
    )
    verify_equal(code, 7)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--socket", "s", "--port", "0", "--idle", "1"],
        ["--socket", "s", "--port", "x", "--idle", "1", "--", "true"],
        ["--port", "0", "--idle", "1", "--", "true"],
    ],
)
def test_the_launcher_refuses_a_bad_call(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_USAGE)
    verify("usage:" in capsys.readouterr().err, "no usage line")


def test_the_launcher_reports_a_command_that_cannot_start(
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = ["--socket", "s", "--port", "0", "--idle", "1", "--", "/nonexistent/wv-command"]
    verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_NOT_STARTED)
    verify("cannot start" in capsys.readouterr().err, "no error line")


def test_the_launcher_reports_a_port_that_is_taken(capsys: pytest.CaptureFixture[str]) -> None:
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen(1)
    try:
        port = str(holder.getsockname()[1])
        argv = ["--socket", "s", "--port", port, "--idle", "1", "--", sys.executable, "-c", "0"]
        verify_equal(wv_relay_launcher.main(argv), wv_relay_launcher.EXIT_NO_LISTENER)
    finally:
        holder.close()
    verify("cannot listen" in capsys.readouterr().err, "no error line")


# Tests of the host relay


class _Endpoint:
    """A fake provider on the host loopback. It answers each GET with `pong:<path>`."""

    def __init__(self) -> None:
        self.paths: list[str] = []
        seen = self.paths

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                seen.append(self.path)
                body = f"pong:{self.path}".encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_a: object) -> None:
                return

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> _Endpoint:
        self.thread.start()
        return self

    def __exit__(self, *_a: object) -> None:
        self.server.shutdown()
        self.server.server_close()


def _get_over_unix(folder: Path, path: str) -> bytes:
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(TIMEOUT)
        sock.connect(str(folder / wv_relay.SOCKET_NAME))
        sock.sendall(f"GET {path} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
        got = bytearray()
        while chunk := sock.recv(4096):
            got += chunk
    return bytes(got)


def test_the_host_relay_carries_one_request_to_its_one_destination() -> None:
    with _Endpoint() as endpoint:
        plan = wv_relay.plan(f"http://127.0.0.1:{endpoint.port}/api", sys.executable)
        with wv_relay.serve(plan):
            reply = _get_over_unix(plan.folder, "/api/ping")
        verify(reply.startswith(b"HTTP/1.0 200") or reply.startswith(b"HTTP/1.1 200"), str(reply))
        verify(reply.endswith(b"pong:/api/ping"), str(reply))
        verify_equal(endpoint.paths, ["/api/ping"])
    verify(not plan.folder.exists(), "serve left the relay folder")


def test_the_host_relay_closes_a_connection_when_the_destination_is_down() -> None:
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    plan = wv_relay.plan(f"http://127.0.0.1:{port}", sys.executable)
    with wv_relay.serve(plan), socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(TIMEOUT)
        sock.connect(str(plan.folder / wv_relay.SOCKET_NAME))
        verify_equal(sock.recv(16), b"")


def test_a_second_bind_in_the_same_folder_fails_and_closes_its_socket() -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)
    first = wv_relay._listen(plan.folder)
    try:
        with pytest.raises(OSError, match="in use"):
            wv_relay._listen(plan.folder)
    finally:
        first.close()
        wv_relay.discard(plan)


def test_the_launch_builder_deletes_the_relay_folder_when_the_launch_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:8319")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    box = fx.materialize(fx.load(fx.names()[0]), "plan", tmp_path / "sb")
    assets = arms.Assets("c0", tmp_path / "export", None, None, sys.executable, tmp_path / "vbin")

    def refuse(*_a: object, **_k: object) -> None:
        msg = "no launch"
        raise HarnessError(msg)

    monkeypatch.setattr(arms, "launch", refuse)
    with pytest.raises(HarnessError, match="no launch"):
        jailed_launch(_Target("claude"), {"model": "m", "effort": "low"}, "p", box, assets)
    verify_equal([p.name for p in tmp_path.glob("wv-relay-*")], [])


def test_serve_with_no_plan_does_nothing() -> None:
    with wv_relay.serve(None):
        pass


def test_serve_deletes_the_folder_when_the_socket_cannot_be_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)

    def refuse(_folder: Path) -> socket.socket:
        msg = "no socket"
        raise OSError(msg)

    monkeypatch.setattr(wv_relay, "_listen", refuse)
    with pytest.raises(OSError, match="no socket"), wv_relay.serve(plan):
        pytest.fail("the body ran with no socket")
    verify(not plan.folder.exists(), "the folder stayed after a failed bind")


def test_the_socket_binds_when_the_folder_path_is_over_108_bytes(tmp_path: Path) -> None:
    deep = tmp_path
    while len(str(deep)) < 130:
        deep /= "deep-folder-name"
    deep.mkdir(parents=True)
    listener = wv_relay._listen(deep)
    try:
        verify((deep / wv_relay.SOCKET_NAME).exists(), "the socket file is missing")
    finally:
        listener.close()


def test_execute_holds_the_relay_open_during_the_run_and_deletes_it_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)
    seen: Doc = {}

    def run(*_a: object, **_k: object) -> proc.CommandResult:
        seen["during"] = (plan.folder / wv_relay.SOCKET_NAME).exists()
        return proc.CommandResult(["x"], 0, "", "")

    monkeypatch.setattr(proc, "run", run)
    launch = arms.Launch(["x"], {}, None, None, plan)
    wv_run_exec.execute(launch, tmp_path, 5.0, tmp_path)
    verify_equal(seen["during"], True)
    verify(not plan.folder.exists(), "execute left the relay folder")


def test_execute_deletes_the_relay_folder_when_the_run_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)

    def run(*_a: object, **_k: object) -> proc.CommandResult:
        msg = "boom"
        raise OSError(msg)

    monkeypatch.setattr(proc, "run", run)
    with pytest.raises(OSError, match="boom"):
        wv_run_exec.execute(arms.Launch(["x"], {}, None, None, plan), tmp_path, 5.0, tmp_path)
    verify(not plan.folder.exists(), "a raised run left the relay folder")


# Test of the real jail


def _netns_jail_works() -> bool:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return False
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-net", "true"]
    return proc.run(argv, Path.cwd(), dict(os.environ), limit=LIMIT).returncode == 0


JAIL_SCRIPT = """
import socket, urllib.request
try:
    abstract = socket.socket(socket.AF_UNIX)
    abstract.settimeout(3)
    abstract.connect("\\0{abstract}")
    print("abstract=connected")
except OSError:
    print("abstract=refused")
try:
    socket.create_connection(("127.0.0.1", {port}), timeout=3).close()
    print("direct=connected")
except OSError:
    print("direct=refused")
body = urllib.request.urlopen("{url}/ping", timeout=10).read().decode()
print("relay=" + body)
"""


@pytest.fixture
def endpoint() -> Iterator[_Endpoint]:
    with _Endpoint() as fake:
        yield fake


@pytest.mark.skipif(not _netns_jail_works(), reason="bubblewrap cannot start a network jail here")
def test_a_real_jail_cannot_reach_a_host_loopback_port_and_relays_one_http_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, endpoint: _Endpoint
) -> None:
    home = tmp_path / "home"
    root = tmp_path / "sb"
    (root / "work").mkdir(parents=True)
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # Control: the same host port answers a connect from outside the jail, and so does an
    # abstract Unix socket of the host.
    socket.create_connection(("127.0.0.1", endpoint.port), timeout=TIMEOUT).close()
    name = f"wv-test-{os.getpid()}-{endpoint.port}"
    abstract = socket.socket(socket.AF_UNIX)
    abstract.bind(f"\0{name}")
    abstract.listen(1)
    with socket.socket(socket.AF_UNIX) as control:
        control.connect(f"\0{name}")
    plan = wv_relay.plan(f"http://127.0.0.1:{endpoint.port}/api", sys.executable)
    script = JAIL_SCRIPT.format(port=endpoint.port, url=plan.url, abstract=name)
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    launch = arms.Launch([sys.executable, "-I", "-c", script], env, None, None, plan)
    jailed = arms.jail(launch, root, [], home=home)
    folder = tmp_path / "out"
    folder.mkdir()
    code, timed_out, _seconds = wv_run_exec.execute(jailed, root / "work", LIMIT, folder)
    stdout = (folder / "stream.jsonl").read_text(encoding="utf-8")
    stderr = (folder / "stderr.txt").read_text(encoding="utf-8")
    verify_equal((code, timed_out), (0, False))
    verify_equal(stdout.split(), ["abstract=refused", "direct=refused", "relay=pong:/api/ping"])
    abstract.close()
    verify_equal(endpoint.paths, ["/api/ping"])
    verify(not plan.folder.exists(), "the run left the relay folder")
    verify(stderr == "", stderr)
