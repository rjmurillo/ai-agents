# taste-lint: ignore file-size, one test module per module under test, here the egress relay.
"""Tests for the egress relay of the run jail (ADR-132 rule 4.1, ledger SEC2).

The unit tests run everywhere with socket pairs and loopback sockets. The last test starts a
real bubblewrap jail with its own network namespace. It uses a fake endpoint on the host
loopback, a stand-in command, and no model, no provider, and no network beyond loopback.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import json
import os
import posixpath
import shutil
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Self

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_attempts, wv_relay, wv_relay_launcher, wv_run_exec
from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_run_launch import jailed_launch
from evals.workflow_value.wv_types import HarnessError, Json
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import TracebackType

    from evals.workflow_value.wv_types import Doc

LIMIT = 60
TIMEOUT = 5.0


def _pair() -> tuple[socket.socket, socket.socket]:
    return socket.socketpair()


def _relay_plan(endpoint: str = "http://127.0.0.1:8319") -> wv_relay.RelayPlan:
    return wv_relay.plan(endpoint, sys.executable)


# Tests of the endpoint


def test_the_endpoint_gets_a_host_a_port_and_a_path_with_no_trailing_slash() -> None:
    verify_equal(
        wv_relay.parse_endpoint("http://127.0.0.1:8319"), wv_relay.Target("127.0.0.1", 8319, "")
    )
    verify_equal(
        wv_relay.parse_endpoint("http://localhost/api/"), wv_relay.Target("localhost", 80, "/api")
    )


@pytest.mark.parametrize(
    "endpoint", ["https://llm.test", "ftp://llm.test", "llm.test:80", "http://", "http://h:bad"]
)
def test_an_endpoint_the_relay_cannot_carry_is_refused(endpoint: str) -> None:
    with pytest.raises(HarnessError, match=r"plain http|names no host|bad port"):
        wv_relay.parse_endpoint(endpoint)


@pytest.mark.parametrize(
    "endpoint",
    ["http://llm.test", "http://10.0.0.5:8319", "http://192.168.1.2", "http://[2001:db8::1]:80"],
)
def test_an_endpoint_off_the_loopback_is_refused(endpoint: str) -> None:
    with pytest.raises(HarnessError, match=r"loopback"):
        wv_relay.parse_endpoint(endpoint)
    verify(
        any(
            "loopback" in line
            for line in wv_relay.endpoint_errors({wv_relay.ENDPOINT_ENV: endpoint})
        )
    )


@pytest.mark.parametrize(
    "endpoint",
    ["http://127.0.0.1:8319", "http://127.5.5.5", "http://[::1]:80", "http://LocalHost:9"],
)
def test_an_endpoint_on_the_loopback_is_carried(endpoint: str) -> None:
    wv_relay.parse_endpoint(endpoint)
    verify_equal(wv_relay.endpoint_errors({wv_relay.ENDPOINT_ENV: endpoint}), [])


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
    verify(longest <= wv_relay.RELAY_IDLE_SECONDS, f"{wv_relay.RELAY_IDLE_SECONDS} < {longest}")


# Tests of the plan and the jail command


def test_a_plan_copies_the_launcher_and_names_the_in_jail_url(tmp_path: Path) -> None:
    plan = _relay_plan("http://127.0.0.1:8319/api/")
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
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    plan = _relay_plan()
    try:
        launch = arms.Launch(["claude", "-p"], {"A": "1"}, "in", None, plan)
        got = arms.jail(launch, Path("/sandbox"), [], home=Path("/home/dev"))
    finally:
        wv_relay.discard(plan)
    head = got.argv[: got.argv.index("--")]
    verify("--unshare-net" in head, "the run jail keeps the host network")
    tmpfs = head.index("--tmpfs", head.index(posixpath.dirname(wv_relay.JAIL_DIR)) - 1)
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


@pytest.mark.usefixtures("launch_folders_in_tmp_path")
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


class _Target(NamedTuple):
    """What picks one run: a harness name and the base arm."""

    harness: str
    arm: str = "base"


def test_the_launch_builder_refuses_an_https_endpoint_and_leaves_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://llm.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    box = fx.materialize(fx.load(fx.names()[0]), "plan", tmp_path / "sb")
    assets = arms.Assets("c0", tmp_path / "export", None, None, sys.executable, tmp_path / "vbin")
    with pytest.raises(HarnessError, match="plain http"):
        jailed_launch(_Target("claude"), {"model": "m", "effort": "low"}, "p", box, assets)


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

            def log_message(self, *_a: Json) -> None:
                """Write no log line."""

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> Self:
        self.thread.start()
        return self

    def __exit__(
        self,
        _type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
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


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_the_host_relay_carries_one_request_to_its_one_destination(
    host: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_connection = socket.create_connection

    def numeric_address(address: tuple[str, int], *, timeout: float) -> socket.socket:
        verify(address[0] in {"127.0.0.1", "::1"}, f"unexpected provider address: {address[0]}")
        return create_connection(address, timeout=timeout)

    monkeypatch.setattr(socket, "create_connection", numeric_address)
    with _Endpoint() as endpoint:
        plan = wv_relay.plan(f"http://{host}:{endpoint.port}/api", sys.executable)
        with wv_relay.serve(plan):
            reply = _get_over_unix(plan.folder, "/api/ping")
        verify(reply.startswith((b"HTTP/1.0 200", b"HTTP/1.1 200")), str(reply))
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
    first = wv_relay.listen_in(plan.folder)
    try:
        with pytest.raises(OSError, match="in use"):
            wv_relay.listen_in(plan.folder)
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

    def refuse(*_a: Json, **_k: Json) -> None:
        msg = "no launch"
        raise HarnessError(msg)

    monkeypatch.setattr(arms, "launch", refuse)
    with pytest.raises(HarnessError, match="no launch"):
        jailed_launch(_Target("claude"), {"model": "m", "effort": "low"}, "p", box, assets)
    verify_equal([p.name for p in tmp_path.glob("wv-relay-*")], [])


def test_serve_with_no_plan_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    bound: list[Path] = []

    def record(folder: Path) -> socket.socket:
        bound.append(folder)
        msg = "serve(None) must not bind a socket"
        raise OSError(msg)

    monkeypatch.setattr(wv_relay, "listen_in", record)
    threads = threading.active_count()
    entered: list[bool] = []
    with wv_relay.serve(None):
        entered.append(True)
    verify_equal((entered, bound, threading.active_count()), ([True], [], threads))


def test_serve_deletes_the_folder_when_the_socket_cannot_be_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)

    def refuse(_folder: Path) -> socket.socket:
        msg = "no socket"
        raise OSError(msg)

    monkeypatch.setattr(wv_relay, "listen_in", refuse)
    with pytest.raises(OSError, match="no socket"), wv_relay.serve(plan):
        pytest.fail("the body ran with no socket")
    verify(not plan.folder.exists(), "the folder stayed after a failed bind")


DEEP_PATH_LENGTH = 130  # over the 108 byte limit of a Unix socket path


def test_the_socket_binds_when_the_folder_path_is_over_108_bytes(tmp_path: Path) -> None:
    deep = tmp_path
    while len(str(deep)) < DEEP_PATH_LENGTH:
        deep /= "deep-folder-name"
    deep.mkdir(parents=True)
    listener = wv_relay.listen_in(deep)
    try:
        verify((deep / wv_relay.SOCKET_NAME).exists(), "the socket file is missing")
    finally:
        listener.close()


def test_execute_holds_the_relay_open_during_the_run_and_deletes_it_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)
    seen: Doc = {}

    def run(*_a: Json, **_k: Json) -> proc.CommandResult:
        seen["during"] = (plan.folder / wv_relay.SOCKET_NAME).exists()
        return proc.CommandResult(["x"], 0, "", "")

    monkeypatch.setattr(proc, "run", run)
    launch = arms.Launch(["x"], {}, None, None, plan)
    wv_run_exec.execute(launch, tmp_path, 5.0, tmp_path)
    verify_equal(seen["during"], expected=True)
    verify(not plan.folder.exists(), "execute left the relay folder")


def test_execute_deletes_the_relay_folder_when_the_run_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = wv_relay.plan("http://127.0.0.1:1", sys.executable)

    def run(*_a: Json, **_k: Json) -> proc.CommandResult:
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
    verify(not stderr, stderr)
