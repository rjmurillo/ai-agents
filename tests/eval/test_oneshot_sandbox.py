"""Tests for the one-shot case sandbox, its trees, and the gateway relay (issue #8331)."""

from __future__ import annotations

import http.server
import shutil
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "eval"))

import _oneshot_relay as relay
import _oneshot_sandbox as sandbox

RELAY = Path(relay.__file__)


def commit(repo: Path, files: dict[str, str | None], message: str) -> str:
    for name, text in files.items():
        target = repo / name
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, *who, "commit", "-q", "--no-verify", "-m", message)
    return sandbox.git_text(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    sandbox.git(root, "init", "-q")
    return root


@pytest.fixture
def upstream() -> Iterator[int]:
    class Hello(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"hello from the gateway")

        def log_message(self, *_args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hello)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as probe:
        return int(probe.getsockname()[1])


def fetch_command(port: int) -> list[str]:
    code = (
        "import urllib.request as u;"
        f"print(u.urlopen('http://127.0.0.1:{port}/', timeout=10).read().decode())"
    )
    return [sys.executable, "-c", code]


class TestTrees:
    def test_export_has_files_and_no_git_metadata(self, repo: Path, tmp_path: Path) -> None:
        sha = commit(repo, {"a/b.py": "x = 1\n"}, "one")
        sandbox.export_tree(repo, sha, tmp_path / "out")
        assert (tmp_path / "out/a/b.py").read_text(encoding="utf-8") == "x = 1\n"
        assert not (tmp_path / "out/.git").exists()
        assert not (tmp_path / "out.tar").exists()

    def test_export_of_an_unknown_commit_fails(self, repo: Path, tmp_path: Path) -> None:
        commit(repo, {"a": "1"}, "one")
        with pytest.raises(sandbox.SandboxError, match="archive"):
            sandbox.export_tree(repo, "0" * 40, tmp_path / "out")

    def test_changed_paths_reads_a_rename_as_two_paths(self, repo: Path) -> None:
        old = commit(repo, {"old name.py": "same\n" * 20}, "one")
        new = commit(repo, {"old name.py": None, "new.py": "same\n" * 20}, "two")
        assert sandbox.changed_paths(repo, old, new) == ["new.py"]
        assert sorted(sandbox.changed_paths(repo, old, new, deleted=True)) == [
            "new.py",
            "old name.py",
        ]

    def test_put_file_writes_an_old_version_and_removes_an_added_file(
        self, repo: Path, tmp_path: Path
    ) -> None:
        old = commit(repo, {"a.py": "old\n"}, "one")
        new = commit(repo, {"a.py": "new\n", "added.py": "added\n"}, "two")
        tree = tmp_path / "tree"
        sandbox.export_tree(repo, new, tree)
        sandbox.put_file(repo, old, "a.py", tree)
        sandbox.put_file(repo, old, "added.py", tree)
        assert (tree / "a.py").read_text(encoding="utf-8") == "old\n"
        assert not (tree / "added.py").exists()

    def test_fresh_history_holds_one_commit_and_no_real_object(
        self, repo: Path, tmp_path: Path
    ) -> None:
        commit(repo, {"a.py": "1\n"}, "one")
        secret = commit(repo, {"a.py": "the merged fix\n"}, "fix")
        base = sandbox.git_text(repo, "rev-parse", "HEAD~1").strip()
        tree = tmp_path / "tree"
        sandbox.export_tree(repo, base, tree)
        sandbox.fresh_history(tree)
        assert sandbox.git_text(tree, "rev-list", "--count", "--all").strip() == "1"
        with pytest.raises(sandbox.SandboxError):
            sandbox.git(tree, "cat-file", "-e", secret)

    def test_borrowed_history_resolves_head_without_changes(
        self, repo: Path, tmp_path: Path
    ) -> None:
        sha = commit(repo, {"a.py": "1\n"}, "one")
        tree = tmp_path / "tree"
        sandbox.export_tree(repo, sha, tree)
        common = sandbox.borrow_history(repo, sha, tree)
        assert common == repo / ".git"
        assert sandbox.git_text(tree, "rev-parse", "HEAD").strip() == sha
        assert sandbox.git_text(tree, "diff", "--name-only").strip() == ""


class TestRelay:
    def test_bytes_cross_both_hops(self, upstream: int, tmp_path: Path) -> None:
        path = tmp_path / "gw.sock"
        host = [sys.executable, str(RELAY), "serve-out", str(path), "127.0.0.1", str(upstream)]
        port = free_port()
        out = subprocess.Popen(host)
        try:
            while not path.exists():
                assert out.poll() is None
            inner = [sys.executable, str(RELAY), "run-in", str(path), str(port), "--"]
            done = subprocess.run(
                [*inner, *fetch_command(port)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
                check=False,
            )
        finally:
            out.terminate()
            out.wait(timeout=10)
        assert done.stdout.strip() == "hello from the gateway", done.stderr

    def test_run_in_returns_the_exit_code_of_the_command(self, tmp_path: Path) -> None:
        command = [sys.executable, "-c", "raise SystemExit(7)"]
        assert relay.run_in(str(tmp_path / "none.sock"), free_port(), command) == 7

    @pytest.mark.parametrize(
        "argv", [[], ["serve-out", "s", "h", "x"], ["run-in", "s", "1", "cmd", "arg"]]
    )
    def test_bad_arguments_exit_2(self, argv: list[str]) -> None:
        assert relay.main(argv) == relay.EXIT_USAGE

    def test_only_the_owner_can_open_the_socket(self, tmp_path: Path) -> None:
        listener = relay.unix_listener(str(tmp_path / "s"))
        try:
            assert (tmp_path / "s").stat().st_mode & 0o777 == 0o600
        finally:
            listener.close()


class TestGateway:
    def test_missing_token_stops_before_a_relay_starts(self, tmp_path: Path) -> None:
        environ = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:1"}
        with pytest.raises(sandbox.SandboxError, match="ANTHROPIC_AUTH_TOKEN"):
            with sandbox.open_gateway(environ, tmp_path / "s"):
                pytest.fail("opened")

    def test_https_gateway_is_refused(self, tmp_path: Path) -> None:
        environ = {"ANTHROPIC_BASE_URL": "https://example.invalid", "ANTHROPIC_AUTH_TOKEN": "t"}
        with pytest.raises(sandbox.SandboxError, match="plain http"):
            with sandbox.open_gateway(environ, tmp_path / "s"):
                pytest.fail("opened")


def usable_bwrap() -> bool:
    if shutil.which("bwrap") is None:
        return False
    probe = ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
    return subprocess.run(probe, capture_output=True, check=False, timeout=20).returncode == 0


class TestSandbox:
    def make(self, tmp_path: Path) -> sandbox.Sandbox:
        for name in ("ws", "out"):
            (tmp_path / name).mkdir()
        return sandbox.Sandbox(Path(sys.prefix), tmp_path / "ws", tmp_path / "out")

    def test_argv_never_carries_the_token(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "sentinel-token")
        gateway = sandbox.Gateway(tmp_path / "s", 8317, "/v1x", "/usr/bin/true")
        argv = self.make(tmp_path).argv(["claude", "--print", "hi"], gateway)
        assert "sentinel-token" not in " ".join(argv)
        assert "http://127.0.0.1:8317/v1x" in argv
        assert argv[-3:] == ["/opt/claude", "--print", "hi"]

    @pytest.mark.skipif(not usable_bwrap(), reason="bubblewrap cannot make a sandbox here")
    def test_no_network_and_no_host_files(self, upstream: int, tmp_path: Path) -> None:
        (tmp_path / "host-secret").write_text("x", encoding="utf-8")
        code = (
            "import os, socket\n"
            f"print(os.path.exists({str(tmp_path / 'host-secret')!r}))\n"
            "s = socket.socket()\ns.settimeout(3)\n"
            f"print(s.connect_ex(('127.0.0.1', {upstream})))\n"
            "open('made', 'w').close()\n"
        )
        argv = self.make(tmp_path).argv([f"{sys.prefix}/bin/python", "-c", code])
        done = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8", check=False, timeout=60
        )
        exists, connect = done.stdout.split()
        assert exists == "False", done.stderr
        assert connect != "0"
        assert (tmp_path / "ws/made").exists()
