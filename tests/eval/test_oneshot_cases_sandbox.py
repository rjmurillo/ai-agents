"""Tests for the one-shot case sandbox, its trees, and the gateway relay (issue #8331)."""

from __future__ import annotations

import os
import shutil
import socket
import stat
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.oneshot_cases import grade, relay, rules, sandbox
from tests.eval.oneshot_cases_support import commit, make_repo
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Generator

LOOPBACK = "127.0.0.1"
EXIT_OF_COMMAND = 7


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


@pytest.fixture
def upstream(tmp_path: Path) -> Generator[int]:
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "hello").write_text("hello from the gateway", encoding="utf-8")
    server = ThreadingHTTPServer(
        (LOOPBACK, 0), partial(SimpleHTTPRequestHandler, directory=str(pages))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def free_port() -> int:
    with socket.create_server((LOOPBACK, 0)) as probe:
        return int(probe.getsockname()[1])


def test_export_has_files_and_no_git_metadata(repo: Path, tmp_path: Path) -> None:
    sha = commit(repo, {"a/b.py": "x = 1\n"}, "one")
    sandbox.export_tree(repo, sha, tmp_path / "out")
    expect_equal(sorted(sandbox.regular_files(tmp_path / "out")), ["a/b.py"])
    expect(not (tmp_path / "out/.git").exists(), "the export holds git metadata")
    expect_equal(sorted(path.name for path in tmp_path.iterdir()), ["out", "repo"])


def test_export_of_an_unknown_commit_fails(repo: Path, tmp_path: Path) -> None:
    commit(repo, {"a": "1"}, "one")
    with pytest.raises(sandbox.SandboxError, match="archive"):
        sandbox.export_tree(repo, "0" * 40, tmp_path / "out")


def test_changed_paths_reads_a_rename_as_two_paths(repo: Path) -> None:
    old = commit(repo, {"old name.py": "same\n" * 20}, "one")
    new = commit(repo, {"old name.py": None, "new.py": "same\n" * 20}, "two")
    expect_equal(sandbox.changed_paths(repo, old, new), ["new.py"])
    both = sandbox.changed_paths(repo, old, new, deleted=True)
    expect_equal(sorted(both), ["new.py", "old name.py"])


def test_put_files_writes_an_old_version_and_removes_an_added_file(
    repo: Path, tmp_path: Path
) -> None:
    old = commit(repo, {"a[1].py": "old\n", "a1.py": "kept\n"}, "one")
    new = commit(repo, {"a[1].py": "new\n", "added.py": "added\n", "a1.py": "newer\n"}, "two")
    tree = tmp_path / "tree"
    sandbox.export_tree(repo, new, tree)
    sandbox.put_files(repo, old, ["a[1].py", "added.py"], tree)
    held = {name: path.read_text("utf-8") for name, path in sandbox.regular_files(tree).items()}
    expect_equal(held, {"a[1].py": "old\n", "a1.py": "newer\n"})


def test_a_path_that_leaves_the_tree_through_a_symlink_is_refused(
    repo: Path, tmp_path: Path
) -> None:
    sha = commit(repo, {"out/a.py": "1\n"}, "one")
    host = tmp_path / "host"
    host.mkdir()
    (host / "a.py").write_text("mine", encoding="utf-8")
    tree = tmp_path / "tree"
    tree.mkdir()
    try:
        (tree / "out").symlink_to(host, target_is_directory=True)
    except OSError:
        pytest.skip("this platform cannot create a symlink")
    with pytest.raises(sandbox.SandboxError, match="leaves the tree"):
        sandbox.put_files(repo, sha, ["out/a.py"], tree)
    expect_equal((host / "a.py").read_text("utf-8"), "mine")


def test_fresh_history_holds_one_commit_and_no_real_object(repo: Path, tmp_path: Path) -> None:
    base = commit(repo, {"a.py": "1\n"}, "one")
    secret = commit(repo, {"a.py": "the merged fix\n"}, "fix")
    tree = tmp_path / "tree"
    sandbox.export_tree(repo, base, tree)
    sandbox.fresh_history(tree)
    expect_equal(sandbox.git(tree, "rev-list", "--count", "--all").strip(), "1")
    with pytest.raises(sandbox.SandboxError):
        sandbox.git(tree, "cat-file", "-e", secret)


def test_borrowed_history_resolves_head_without_changes(repo: Path, tmp_path: Path) -> None:
    sha = commit(repo, {"a.py": "1\n"}, "one")
    tree = tmp_path / "tree"
    sandbox.export_tree(repo, sha, tree)
    expect_equal(sandbox.borrow_history(repo, sha, tree), repo / ".git/objects")
    expect_equal(sandbox.git(tree, "rev-parse", "HEAD").strip(), sha)
    expect_equal(sandbox.git(tree, "diff", "--name-only"), "")


def test_bytes_cross_both_hops(upstream: int, tmp_path: Path) -> None:
    path, port = tmp_path / "gw.sock", free_port()
    code = "import sys, urllib.request as u; print(u.urlopen(sys.argv[1], timeout=10).read())"
    fetch = [sys.executable, "-c", code, f"http://{LOOPBACK}:{port}/hello"]
    argv = [sys.executable, relay.__file__, str(path), str(port), *fetch]
    listener = relay.unix_listener(path)
    with relay.serving(listener, lambda: relay.tcp_connect(LOOPBACK, upstream)):
        _, stdout, stderr, _ = sandbox.run_process(argv, tmp_path, os.environ, timeout=30)
    expect("hello from the gateway" in stdout, stderr)


def test_the_relay_returns_the_exit_code_of_the_command(tmp_path: Path) -> None:
    command = [sys.executable, "-c", f"raise SystemExit({EXIT_OF_COMMAND})"]
    argv = [str(tmp_path / "none.sock"), str(free_port()), *command]
    expect_equal(relay.main(argv), EXIT_OF_COMMAND)


@pytest.mark.parametrize(
    "argv", [[], ["s", "1"], ["s", "port", "x"], ["s", "65536", "x"], ["s", "\u00b2", "x"]]
)
def test_bad_relay_arguments_are_a_usage_error(argv: list[str]) -> None:
    expect_equal(relay.main(argv), relay.EXIT_USAGE)


def test_only_the_owner_can_open_the_socket(tmp_path: Path) -> None:
    with relay.unix_listener(tmp_path / "s"):
        expect_equal(stat.S_IMODE((tmp_path / "s").stat().st_mode), relay.OWNER_ONLY)


@pytest.mark.parametrize(
    ("environ", "problem"),
    [
        ({"ANTHROPIC_BASE_URL": "http://127.0.0.1:1"}, "ANTHROPIC_AUTH_TOKEN"),
        ({"ANTHROPIC_AUTH_TOKEN": "t"}, "ANTHROPIC_BASE_URL"),
        (
            {"ANTHROPIC_BASE_URL": "https://example.invalid", "ANTHROPIC_AUTH_TOKEN": "t"},
            "plain http",
        ),
        (
            {"ANTHROPIC_BASE_URL": "http://192.0.2.1:80", "ANTHROPIC_AUTH_TOKEN": "t"},
            "on this machine",
        ),
    ],
)
def test_a_gateway_the_sandbox_cannot_relay_is_refused(
    environ: dict[str, str], problem: str, tmp_path: Path
) -> None:
    with pytest.raises(sandbox.SandboxError, match=problem):
        sandbox.read_gateway(environ, tmp_path / "s")


@pytest.mark.parametrize(
    ("host", "address"), [("localhost", LOOPBACK), (LOOPBACK, LOOPBACK), ("[::1]", "::1")]
)
def test_the_relay_connects_to_a_fixed_loopback_address(
    host: str, address: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/true")
    environ = {"ANTHROPIC_BASE_URL": f"http://{host}:1", "ANTHROPIC_AUTH_TOKEN": "t"}
    expect_equal(sandbox.read_gateway(environ, tmp_path / "s")[1], address)


def test_a_connection_to_a_gateway_has_a_silence_limit(upstream: int) -> None:
    with relay.tcp_connect(LOOPBACK, upstream) as link:
        expect_equal(link.gettimeout(), relay.SILENCE_TIMEOUT_SECONDS)


def test_a_silent_gateway_closes_a_client_that_stays_open() -> None:
    client, left = socket.socketpair()
    right, gateway = socket.socketpair()
    right.settimeout(0.05)
    with client, gateway:
        both = threading.Thread(target=relay.bridge, args=(left, right), daemon=True)
        both.start()
        both.join(10)
        expect(not both.is_alive(), "the bridge still waits for the client")
        expect_equal(client.recv(1), b"")


def test_git_ignores_the_repository_of_the_caller(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "other"))
    expect_equal(sandbox.git(repo, "rev-parse", "--show-toplevel").strip(), str(repo.resolve()))


def make_sandbox(tmp_path: Path) -> sandbox.Sandbox:
    for name in ("ws", "out"):
        (tmp_path / name).mkdir()
    return sandbox.Sandbox(Path(sys.prefix), tmp_path / "ws", tmp_path / "out")


def test_argv_never_carries_the_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "sentinel-token")
    gateway = sandbox.Gateway(tmp_path / "s", 8317, "/v1x", "/usr/bin/true")
    argv = make_sandbox(tmp_path).argv(["claude", "--print", "hi"], gateway)
    expect("sentinel-token" not in " ".join(argv), "the token is on the command line")
    expect("http://127.0.0.1:8317/v1x" in argv, "the model URL is not the relay")
    expect_equal(argv[-3:], ["/opt/claude", "--print", "hi"])


PYTHON_ROOT = (Path(sys.prefix) / "bin/python").resolve().parents[1]


@pytest.mark.parametrize("home", [PYTHON_ROOT / "me", Path(sys.prefix), Path(sys.prefix) / "me"])
def test_a_python_mount_that_holds_the_home_directory_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, home: Path
) -> None:
    box = make_sandbox(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: home)
    with pytest.raises(sandbox.SandboxError, match="holds the home directory"):
        box.argv(["true"])


@pytest.mark.parametrize("held", ["/usr/src/tool", "/etc/tool", str(PYTHON_ROOT / "src")])
def test_a_mount_that_holds_the_checkout_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, held: str
) -> None:
    box = make_sandbox(tmp_path)
    monkeypatch.setattr(sandbox, "REPO_ROOT", Path(held))
    with pytest.raises(sandbox.SandboxError, match="holds this checkout"):
        box.argv(["true"])


def usable_bwrap() -> bool:
    if shutil.which("bwrap") is None:
        return False
    probe = ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
    code, *_ = sandbox.run_process(probe, Path.cwd(), os.environ, timeout=20)
    return bool(code == 0)


#: The Cradle Sandbox workflow sets this variable, and a skip there is a failure.
needs_sandbox = pytest.mark.skipif(
    not os.environ.get("CRADLE_REQUIRE_SANDBOX") and not usable_bwrap(),
    reason="bubblewrap cannot make a sandbox here",
)


@needs_sandbox
def test_no_network_and_no_host_files(upstream: int, tmp_path: Path) -> None:
    (tmp_path / "host-secret").write_text("x", encoding="utf-8")
    code = (
        "import pathlib, socket, sys\n"
        "print(pathlib.Path(sys.argv[1]).exists())\n"
        "s = socket.socket()\ns.settimeout(3)\n"
        "print(s.connect_ex(('127.0.0.1', int(sys.argv[2]))))\n"
        "pathlib.Path('made').touch()\n"
    )
    command = [f"{sys.prefix}/bin/python", "-c", code]
    argv = make_sandbox(tmp_path).argv([*command, str(tmp_path / "host-secret"), str(upstream)])
    _, stdout, stderr, _ = sandbox.run_process(argv, tmp_path, os.environ, timeout=60)
    expect(stdout.startswith("False\n"), stderr)
    expect(stdout.split()[-1] != "0", "the sandbox reached the network")
    expect((tmp_path / "ws/made").exists(), "the workspace is not writable")


@needs_sandbox
def test_a_socket_that_a_network_namespace_does_not_hold_is_refused(tmp_path: Path) -> None:
    code = (
        "import errno, socket\n"
        "try:\n    socket.socket(socket.AF_VSOCK)\n"
        "except OSError as exc:\n    print(errno.errorcode[exc.errno])\n"
    )
    argv = make_sandbox(tmp_path).argv([f"{sys.prefix}/bin/python", "-c", code])
    _, stdout, stderr, _ = sandbox.run_process(argv, tmp_path, os.environ, timeout=60)
    expect_equal((stdout, stderr), ("EAFNOSUPPORT\n", ""))


@needs_sandbox
def test_a_test_cannot_become_root_in_a_new_namespace(tmp_path: Path) -> None:
    argv = make_sandbox(tmp_path).argv(["unshare", "-Ur", "id", "-u"])
    code, stdout, _, _ = sandbox.run_process(argv, tmp_path, os.environ, timeout=60)
    expect(code != 0, f"the namespace was made for user {stdout}")


@needs_sandbox
def test_the_grader_runs_pytest_in_the_sandbox(repo: Path, tmp_path: Path) -> None:
    body = "import pathlib\ndef test_a():\n    assert pathlib.Path.cwd().name == 'work'\n"
    commit(repo, {"tests/test_x.py": body + "def test_b():\n    assert 0\n"}, "one")
    found = grade.run_tests(
        Path(sys.prefix), repo, tmp_path / "out", ["tests/test_x.py"], repo / ".git"
    )
    expect_equal(found["tests.test_x::test_a"], rules.PASSED)
    expect(found["tests.test_x::test_b"].startswith("assert 0"), str(found))
