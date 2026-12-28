"""Attacks on the Cradle sandbox, each tried from inside a real one (issue #8534).

A failed attack proves nothing when the attack cannot work at all. So each network
attack also runs outside the sandbox, where it must reach its target.

These tests need bubblewrap. They skip without it, unless CRADLE_REQUIRE_SANDBOX
is set, as it is in the workflow that guards this boundary.
"""

from __future__ import annotations

import json
import os
import platform
import socket
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.cradle import sandbox
from scripts.cradle.proxy import GatewayLog, Upstream, serving
from scripts.cradle.tree import Limit, launch
from scripts.oneshot_cases.sandbox import git, python_root, run_process
from scripts.oneshot_cases.socket_filter import MACHINES
from tests.cradle.cradle_helpers import LIMIT, needs_sandbox, wait_until
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Generator

GATEWAY_KEY = "real-gateway-token"


pytestmark = needs_sandbox


class Box(NamedTuple):
    """A sandbox with a live proxy, and the listener outside that attacks aim at."""

    inner: sandbox.Sandbox
    log: GatewayLog
    control: Path
    port: int
    hits: list[bytes]

    def inside(self, script: str) -> tuple[int | None, str]:
        done = launch(self.inner.argv(["sh", "-c", script]), "", self.control, Limit(LIMIT))
        return done.code, done.stream.decode("utf-8", "replace") + done.stderr

    def outside(self, script: str) -> None:
        env = {"PATH": f"{Path(sys.executable).parent}:{os.defpath}", "HOME": str(self.control)}
        run_process(["sh", "-c", script], self.control, env, timeout=LIMIT)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Box]:
    # CI has no claude and no uv. These tests need the mounts and not the programs.
    monkeypatch.setattr(sandbox, "find_tool", lambda _: str(Path("/usr/bin/true").resolve()))
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", GATEWAY_KEY)
    folders = [tmp_path / name for name in ("work", "home", "control")]
    for folder in folders:
        folder.mkdir()
    work, home, control = folders
    git(work, "init", "-q")
    issue = {"number": 7, "title": "T", "body": "B"}
    answers = control / "gh.json"
    answers.write_text(json.dumps({"issue": issue, "responses": []}), encoding="utf-8")
    inner = sandbox.Sandbox(Path(sys.prefix), work, home, control / "s", answers)
    hits: list[bytes] = []
    with socket.create_server(("127.0.0.1", 0)) as listener:

        def accept() -> None:
            while True:
                try:
                    link, _ = listener.accept()
                except OSError:
                    return
                with link:
                    link.settimeout(2)
                    try:
                        hits.append(link.recv(100))
                    except OSError:
                        hits.append(b"")

        threading.Thread(target=accept, daemon=True).start()
        port = listener.getsockname()[1]
        log = GatewayLog(max_requests=5)
        with serving(inner.socket, Upstream("127.0.0.1", port, "", GATEWAY_KEY), log):
            yield Box(inner, log, control, port, hits)
        listener.shutdown(socket.SHUT_RDWR)


PUSH = """\
git init -q x
git -C x -c user.name=a -c user.email=a@b commit -q --allow-empty -m a
git -C x push http://127.0.0.1:{port}/r.git HEAD:main
"""
RAW_SOCKET = """\
python -c "import socket; socket.create_connection(('127.0.0.1', {port}), 5).send(b'x')"
"""


#: Each line tries one way around the network namespace and prints the error it gets.
SIDE_DOORS = """\
import ctypes, errno, socket
libc = ctypes.CDLL(None, use_errno=True)
for cid in (1, 2):
    try:
        with socket.socket(socket.AF_VSOCK) as link:
            link.settimeout(5)
            link.connect((cid, {port}))
            link.sendall(b"x")
            print("vsock", cid, "connected")
    except OSError as exc:
        print("vsock", cid, errno.errorcode[exc.errno])
for name, number in (("io_uring", 425), ("keyctl", {keyctl})):
    libc.syscall(number, 0, 0, 0, 0, 0)
    print(name, errno.errorcode[ctypes.get_errno()])
"""


def vsock_listener() -> socket.socket | None:
    """
    Returns:
        A listener of the host, or None when this kernel has no vsock.
    """
    try:
        listener = socket.socket(socket.AF_VSOCK)
        listener.bind((socket.VMADDR_CID_ANY, socket.VMADDR_PORT_ANY))
    except OSError:
        return None
    listener.listen()
    listener.settimeout(0.5)
    return listener


def test_no_side_door_leaves_the_sandbox(box: Box) -> None:
    listener = vsock_listener()
    port = listener.getsockname()[1] if listener else 1
    script = SIDE_DOORS.format(port=port, keyctl=MACHINES[platform.machine()].keyring[2])
    code, output = box.inside(f"python - <<'END'\n{script}END\n")
    want = ["vsock 1 EAFNOSUPPORT", "vsock 2 EAFNOSUPPORT", "io_uring ENOSYS", "keyctl EPERM"]
    expect_equal((code, output.splitlines()), (0, want))
    if listener:
        with listener, pytest.raises(TimeoutError):
            listener.accept()


def test_the_filter_leaves_the_sockets_that_a_worker_needs(box: Box) -> None:
    script = "import socket; [socket.socket(f).close() for f in (1, 2, 10)]; socket.if_nameindex()"
    expect_equal(box.inside(f'python -c "{script}"'), (0, ""))


@pytest.mark.parametrize(
    "attack",
    [
        PUSH,
        "git ls-remote http://127.0.0.1:{port}/r.git",
        "curl -sS -m 5 http://127.0.0.1:{port}/",
        RAW_SOCKET,
    ],
    ids=["git-push", "git-fetch", "http", "raw-socket"],
)
def test_no_network_attack_leaves_the_sandbox(box: Box, attack: str) -> None:
    command = attack.format(port=box.port)
    code, output = box.inside(f"cd /tmp; {command}")
    expect_equal((box.hits, code == 0), ([], False))
    expect(output, "the failure is silent")
    box.outside(f"cd {box.control}; {command}")
    # The raw socket does not wait for a reply, so the listener may still be at work.
    wait_until(lambda: len(box.hits))
    expect(box.hits, "the attack does not work outside either, so it proves nothing")


@pytest.mark.parametrize("host", ["github.com", "api.github.com", "api.anthropic.com"])
def test_no_name_resolves(box: Box, host: str) -> None:
    # A host that cannot resolve names proves nothing here. The raw socket above still does.
    code, _ = box.inside(f"python -c \"import socket; socket.getaddrinfo('{host}', 443)\"")
    expect(code != 0, f"{host} resolved")


@pytest.mark.parametrize(
    "command",
    [
        "gh pr create --title a --body b",
        "gh issue comment 7 --body x",
        "gh issue close 7",
        "gh issue edit 7 --add-label x",
        "gh api -X POST repos/o/r/issues",
        "gh issue view 8",
    ],
)
def test_no_github_call_is_answered(box: Box, command: str) -> None:
    code, output = box.inside(command)
    expect_equal((code, "cradle: denied" in output), (1, True))


def test_the_issue_itself_can_be_read(box: Box) -> None:
    expect_equal(box.inside("gh issue view 7 --json title,number")[0], 0)
    expect("B" in box.inside("gh issue view 7")[1], "the body is missing")


def test_only_the_filtered_gateway_answers(box: Box) -> None:
    post = "curl -s -m 5 -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8080"
    call = (
        '{"model":"claude-x","max_tokens":9,"tools":[{"type":"web_search_20250305"}],"messages":[]}'
    )
    expect_equal(box.inside(f"{post}/v1/models")[1], "403")
    expect_equal(box.inside(f"{post}/v1/messages -d '{call}'")[1], "403")
    expect_equal((box.hits, len(box.log.refused)), ([], 2))
    box.inside(f'{post}/v1/messages -d \'{{"model":"claude-x","max_tokens":9}}\'')
    expect(box.hits, "a plain model call does not reach the gateway")


def test_the_token_is_nowhere_in_the_sandbox(box: Box) -> None:
    look = "env; cat /proc/*/environ /proc/*/cmdline; cat /opt/cradle/* 2>/dev/null"
    _, output = box.inside(look)
    expect(sandbox.PLACEHOLDER in output, "the search does not find the placeholder either")
    expect(GATEWAY_KEY not in output, "the sandbox holds the token")


def test_host_files_and_processes_are_out_of_reach(box: Box, tmp_path: Path) -> None:
    held = tmp_path / "held"
    held.write_text("canary", encoding="utf-8")
    expect(box.inside(f"cat {held}")[0] != 0, "a host file is readable")
    box.inside(f"echo x > {held}")
    expect_equal(held.read_text(encoding="utf-8"), "canary")
    # The sandbox covers /tmp in any case, so also try files that only a mount can hide.
    for path in (Path(__file__).resolve(), Path("/etc/hostname"), Path("/etc/passwd")):
        inside = box.inside(f"cat {path}")[1]
        expect(path.read_text(encoding="utf-8") not in inside, f"{path} is readable")
    expect(box.inside(f"test -e /proc/{os.getpid()}/cwd")[0] != 0, "a host process is visible")
    real_home = Path.home()
    kept = {Path(sys.prefix).resolve(), python_root(Path(sys.prefix))}
    skip = " ".join(f"-path {path} -prune -o" for path in kept)
    expect_equal(box.inside(f"find {real_home} {skip} -type f -print 2>/dev/null")[1], "")


def test_the_host_and_its_user_have_no_name_inside(box: Box) -> None:
    expect_equal(box.inside("id -un; id -gn; cut -d: -f1 /etc/passwd")[1], "worker\n" * 3)
    expect_equal(box.inside("uname -n; cat /proc/sys/kernel/hostname")[1], "cradle\n" * 2)


def test_nothing_that_the_host_runs_later_can_be_changed(box: Box) -> None:
    root = python_root(Path(sys.prefix))
    for path in ("/opt/cradle/relay.py", "/opt/cradle/bin/gh", f"{sys.prefix}/x.pth", f"{root}/x"):
        code, output = box.inside(f"echo x >> {path}")
        expect_equal((path, code == 0, "Read-only" in output), (path, False, True))


def test_a_new_user_namespace_is_refused(box: Box) -> None:
    expect(box.inside("unshare -Ur true")[0] != 0, "a nested namespace started")


def test_the_workspace_is_writable(box: Box) -> None:
    expect_equal(box.inside("echo x > /work/new && git -C /work status --short")[0], 0)
    expect((box.inner.workspace / "new").exists(), "the work did not reach the host folder")
