"""A Serena start from a fresh clone must leave the git tree clean.

Serena re-saves `.serena/project.yml` on load when the file lacks a key that the
running Serena version knows. An unpinned launch therefore dirtied the tracked
file each time upstream added a key. The repo pins one Serena commit, and the
tracked file holds every key that commit knows. A pin bump that adds a key fails
here until the same change commits the completed file.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

from scripts.sync_mcp_config import transform_for_factory, transform_for_vscode

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT_FILE = ".serena/project.yml"
PINNED_SOURCE = re.compile(r"git\+https://github\.com/oraios/serena@[0-9a-f]{40}")
REPLY_DEADLINE_SECONDS = 100
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "clean-tree-test", "version": "0"},
    },
}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_serena_source_is_pinned_to_a_commit() -> None:
    args = _load(REPO_ROOT / ".mcp.json")["mcpServers"]["serena"]["args"]
    assert PINNED_SOURCE.fullmatch(args[args.index("--from") + 1])


@pytest.mark.parametrize(
    ("target", "transform"),
    [(".factory/mcp.json", transform_for_factory), (".vscode/mcp.json", transform_for_vscode)],
)
def test_generated_configs_carry_the_same_serena_launch(target: str, transform) -> None:
    root_key = "servers" if target.startswith(".vscode") else "mcpServers"
    expected = transform(_load(REPO_ROOT / ".mcp.json"))[root_key]["serena"]
    assert _load(REPO_ROOT / target)[root_key]["serena"] == expected


def _clean_env(**extra: str) -> dict[str, str]:
    """Drop GIT_* so a hook's repository variables cannot redirect the clone."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return env | extra


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=_clean_env(),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    return done.stdout


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """Clone HEAD with the root files and `.serena`, which is all Serena's config load reads."""
    if shutil.which("uvx") is None:
        if os.environ.get("CI"):
            pytest.fail("uvx is missing on CI, so the Serena start check cannot run")
        pytest.skip("uvx is not installed")
    target = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", "--no-checkout", str(REPO_ROOT), str(target))
    _git(target, "sparse-checkout", "set", "--cone", ".serena")
    _git(target, "checkout", "--quiet")
    return target


def _wait_for_reply(server: subprocess.Popen[bytes], log: Path) -> None:
    """Return at the initialize reply. Serena loads its project config before it replies."""
    assert server.stdout is not None
    deadline = time.monotonic() + REPLY_DEADLINE_SECONDS
    output = b""
    with selectors.DefaultSelector() as selector:
        selector.register(server.stdout, selectors.EVENT_READ)
        while (left := deadline - time.monotonic()) > 0:
            if not selector.select(left):
                break
            chunk = os.read(server.stdout.fileno(), 65536)
            if not chunk:
                break
            output += chunk
            for line in output.split(b"\n")[:-1]:
                if line.startswith(b"{") and json.loads(line).get("id") == 1:
                    assert "result" in json.loads(line), line
                    return
    tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
    pytest.fail(f"Serena sent no initialize reply. Log tail:\n{tail}")


def _start_serena(clone: Path, home: Path) -> None:
    """Start Serena the way the clone's own `.mcp.json` does, then stop it after its first reply."""
    config = _load(clone / ".mcp.json")["mcpServers"]["serena"]
    args = [arg.replace("${workspaceFolder:-.}", ".") for arg in config["args"]]
    home.mkdir()
    log = home / "stderr.log"
    with log.open("wb") as stderr:
        server = subprocess.Popen(
            [config["command"], *args, "--enable-web-dashboard", "false"],
            cwd=clone,
            env=_clean_env(SERENA_HOME=str(home)),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            start_new_session=True,
        )
        try:
            assert server.stdin is not None
            server.stdin.write(json.dumps(INITIALIZE).encode() + b"\n")
            server.stdin.flush()
            _wait_for_reply(server, log)
        finally:
            # The group holds uvx, Serena, and the language servers it spawned.
            os.killpg(server.pid, signal.SIGKILL)
            server.communicate()


@pytest.mark.integration
@pytest.mark.skipif(os.name == "nt", reason="uses POSIX process groups")
def test_serena_start_leaves_a_fresh_clone_clean(clone: Path, tmp_path: Path) -> None:
    _start_serena(clone, tmp_path / "home")
    assert _git(clone, "status", "--porcelain") == "", _git(clone, "diff")


@pytest.mark.integration
@pytest.mark.skipif(os.name == "nt", reason="uses POSIX process groups")
def test_check_detects_a_project_file_that_lacks_a_key(clone: Path, tmp_path: Path) -> None:
    """Negative control: a start that never loaded the project would pass the test above."""
    project_file = clone / PROJECT_FILE
    text = project_file.read_text(encoding="utf-8")
    shortened = re.sub(r"^read_only:.*\n", "", text, flags=re.MULTILINE)
    assert shortened != text
    project_file.write_text(shortened, encoding="utf-8")
    _git(clone, "add", PROJECT_FILE)
    before = _git(clone, "diff", "--name-only")
    _start_serena(clone, tmp_path / "home")
    assert (before, _git(clone, "diff", "--name-only").strip()) == ("", PROJECT_FILE)
