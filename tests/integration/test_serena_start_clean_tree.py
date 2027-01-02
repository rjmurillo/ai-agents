"""A Serena start from a fresh clone must leave the git tree clean.

Serena re-saves `.serena/project.yml` on load when the file lacks a key that the
running Serena version knows. An unpinned launch therefore dirtied the tracked
file each time upstream added a key. The repo pins one Serena commit, and the
tracked file holds every key that commit knows. A pin bump that adds a key fails
here until the same change commits the completed file.

The check covers one start, the initialize reply, and the shutdown. It does not
cover writes that a later tool call makes.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from scripts.sync_mcp_config import transform_for_factory, transform_for_vscode
from tests.lib.python_process import output, run_process
from tests.require_support import require, require_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT_FILE = ".serena/project.yml"
PINNED_SOURCE = re.compile(r"git\+https://github\.com/oraios/serena@[0-9a-f]{40}")
GIT_SECONDS = 60
# A runner without a uv cache also installs Serena in this time (79 s when measured).
SERENA_SECONDS = 180
# One start, at most six git calls, and 30 s to spare, so a slow step fails by its own limit.
TEST_SECONDS = SERENA_SECONDS + 6 * GIT_SECONDS + 30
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


def _serena(config: Path, root_key: str = "mcpServers") -> dict:
    return json.loads(config.read_text(encoding="utf-8"))[root_key]["serena"]


def test_serena_source_is_pinned_to_a_commit() -> None:
    args = _serena(REPO_ROOT / ".mcp.json")["args"]
    source = args[args.index("--from") + 1]
    if not PINNED_SOURCE.fullmatch(source):
        pytest.fail(f"Serena is not pinned to a commit: {source}")


@pytest.mark.parametrize(
    ("target", "root_key", "transform"),
    [
        (".factory/mcp.json", "mcpServers", transform_for_factory),
        (".vscode/mcp.json", "servers", transform_for_vscode),
    ],
)
def test_generated_configs_carry_the_same_serena_launch(
    target: str, root_key: str, transform
) -> None:
    source = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    expected = transform(source)[root_key]["serena"]
    if _serena(REPO_ROOT / target, root_key) != expected:
        pytest.fail(f"{target} does not carry the .mcp.json launch: {expected}")


def _require_uvx() -> None:
    """Skip without uvx on a workstation, but fail on CI, where a skip would hide the check.

    Reads GITHUB_ACTIONS because `tests/conftest.py` clears CI from every test.
    """
    if shutil.which("uvx") is not None:
        return
    if os.environ.get("GITHUB_ACTIONS"):
        pytest.fail("uvx is missing on CI, so the Serena start check cannot run")
    pytest.skip("uvx is not installed")


@pytest.mark.parametrize(
    ("github_actions", "outcome"),
    [("true", pytest.fail.Exception), ("", pytest.skip.Exception)],
)
def test_missing_uvx_fails_on_ci_and_skips_elsewhere(
    monkeypatch: pytest.MonkeyPatch, github_actions: str, outcome: type[BaseException]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", github_actions)
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(outcome):
        _require_uvx()


def _git(cwd: Path, *args: str) -> str:
    done = run_process(["git", *args], cwd=cwd, timeout=GIT_SECONDS)
    require_equal((args, done.returncode, done.stderr), (args, 0, ""))
    return done.stdout


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """Clone HEAD with the root files and `.serena`, which is all Serena's config load reads.

    Returns:
        The root of the clone.
    """
    _require_uvx()
    target = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", "--no-checkout", str(REPO_ROOT), str(target))
    _git(target, "sparse-checkout", "set", "--cone", ".serena")
    _git(target, "checkout", "--quiet")
    return target


def _start_serena(clone: Path, home: Path) -> None:
    """Run the clone's own `.mcp.json` launch. Serena exits after its reply, when stdin closes.

    Two things differ from a real launch: the web dashboard is off, and SERENA_HOME
    is temporary, so the test does not touch the user's Serena state.
    """
    launch = _serena(clone / ".mcp.json")
    args = [arg.replace("${workspaceFolder:-.}", ".") for arg in launch["args"]]
    done = run_process(
        [launch["command"], *args, "--enable-web-dashboard", "false"],
        stdin=json.dumps(INITIALIZE) + "\n",
        cwd=clone,
        env=os.environ | {"SERENA_HOME": str(home)},
        timeout=SERENA_SECONDS,
    )
    replies = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    started = any(reply.get("id") == 1 and "result" in reply for reply in replies)
    log = f"exit {done.returncode}\n{output(done)[-4000:]}"
    require(started and not done.returncode, f"Serena did not start and stop cleanly: {log}")


@pytest.mark.integration
@pytest.mark.timeout(TEST_SECONDS)
def test_serena_start_leaves_a_fresh_clone_clean(clone: Path, tmp_path: Path) -> None:
    _start_serena(clone, tmp_path / "home")
    dirty = _git(clone, "status", "--porcelain")
    if dirty:
        pytest.fail(f"the start left the tree dirty:\n{dirty}{_git(clone, 'diff')}")


@pytest.mark.integration
@pytest.mark.timeout(TEST_SECONDS)
def test_check_detects_a_project_file_that_lacks_a_key(clone: Path, tmp_path: Path) -> None:
    """Negative control: a start that never loaded the project would pass the test above."""
    project_file = clone / PROJECT_FILE
    shortened, removed = re.subn(
        r"^read_only:.*\n", "", project_file.read_text(encoding="utf-8"), flags=re.MULTILINE
    )
    require_equal(removed, 1)
    project_file.write_text(shortened, encoding="utf-8")
    _git(clone, "add", PROJECT_FILE)
    require(not _git(clone, "diff", "--name-only"), "the clone is dirty before the start")
    _start_serena(clone, tmp_path / "home")
    rewritten = _git(clone, "diff", "--name-only").strip()
    if rewritten != PROJECT_FILE:
        pytest.fail(f"Serena did not add the key back, so the check is blind: {rewritten!r}")
