"""Tests for the jail of wv_arms.py: how it wraps a launch and lists its binds.

No test starts a model or a jailed process.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_jail
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_support import unmask_tmp
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json


REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"


def launch() -> Json:
    return arms.Launch(["claude", "-p"], {"HOME": "/sandbox/home"}, "prompt", "/plugin")


def test_jail_wraps_the_launch_and_keeps_env_stdin_and_plugin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    jailed = arms.jail(launch(), Path("/sandbox"), [Path("/tools/a")], home=Path("/home/dev"))
    verify_equal(jailed.argv[0], "/usr/bin/bwrap")
    verify_equal(jailed.argv[-2:], ["claude", "-p"])
    verify_equal(jailed.argv[jailed.argv.index("--") + 1 :], ["claude", "-p"])
    verify_equal(jailed.env, {"HOME": "/sandbox/home"})
    verify_equal(jailed.stdin, "prompt")
    verify_equal(jailed.plugin_root, "/plugin")


def test_jail_mounts_root_read_only_hides_home_and_tmp_and_binds_only_the_sandbox_writable(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail(launch(), Path("/sandbox"), [Path("/tools/a")], home=Path("/home/dev")).argv
    text = " ".join(argv[: argv.index("--")])
    verify("--ro-bind / /" in text)
    verify("--tmpfs /home/dev" in text)
    # The jail hides these system folders, so the test needs their real paths as data.
    hidden = (Path(os.sep, "tmp"), Path(os.sep, "var", "tmp"), Path(os.sep, "run"))
    for folder in hidden:
        verify(f"--tmpfs {folder} " in text)
    verify("--ro-bind /tools/a /tools/a" in text)
    verify("--unshare-pid" in argv)
    verify("--die-with-parent" in argv)
    verify({"--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"} <= set(argv))
    verify("--new-session" in argv)
    verify("--chdir /sandbox/work" in text)
    writable = [argv[i + 1] for i, word in enumerate(argv) if word == "--bind"]
    verify_equal(writable, ["/sandbox"])
    verify("--unshare-net" not in argv)


def test_jail_orders_mounts_so_that_later_ones_show_inside_the_hidden_home(
    monkeypatch: pytest.MonkeyPatch,
):
    # bwrap applies mounts in order. The empty home must come before the
    # read-only tool folders and the sandbox, or it would cover them.
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail(
        launch(), Path("/home/dev/runs/s1"), [Path("/home/dev/tools")], home=Path("/home/dev")
    ).argv
    hide = argv.index("/home/dev")
    tool = argv.index("/home/dev/tools")
    box = argv.index("/home/dev/runs/s1")
    verify_equal(argv[hide - 1], "--tmpfs")
    verify(hide < tool < box)


def test_jail_shows_a_kept_folder_again_only_when_it_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # A kept folder sits under a hidden one, so its mount must come later.
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    kept = tmp_path / "run" / "resolve"
    kept.mkdir(parents=True)
    monkeypatch.setattr(wv_jail, "JAIL_HIDDEN", (str(tmp_path / "run"),))
    monkeypatch.setattr(wv_jail, "JAIL_KEPT", (str(kept), str(tmp_path / "run" / "absent")))
    argv = arms.jail(launch(), Path("/sandbox"), [], home=Path("/home/dev")).argv
    text = " ".join(argv)
    verify(f"--ro-bind {kept} {kept}" in text)
    verify("absent" not in text)
    verify(argv.index(str(tmp_path / "run")) < argv.index(str(kept)))


def test_jail_without_bwrap_raises(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(HarnessError, match="bwrap"):
        arms.jail(launch(), Path("/sandbox"), [])


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_jail_binds_lists_assets_and_tool_folders_that_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    export = tmp_path / "arms" / "sha" / "export"
    venv_bin = tmp_path / "venv" / "bin"
    py_home = tmp_path / "py" / "bin"
    tool_bin = tmp_path / "tools" / "bin"
    node_bin = tmp_path / "node" / "bin"
    for folder in (export, venv_bin, py_home, tool_bin, node_bin):
        folder.mkdir(parents=True)
    unmask_tmp(monkeypatch, tmp_path)
    (py_home / "python3").write_text("", encoding="utf-8")
    (venv_bin / "python").symlink_to(py_home / "python3")
    (tool_bin / "claude").write_bytes(wv_jail.ELF_MAGIC)
    (node_bin / "node").write_bytes(wv_jail.ELF_MAGIC)
    found = {"claude": str(tool_bin / "claude"), "node": str(node_bin / "node")}
    monkeypatch.setattr(shutil, "which", found.get)
    assets = arms.Assets("sha", export, None, None, str(venv_bin / "python"), venv_bin)
    binds = arms.jail_binds(assets, "toolkit")
    verify_equal(binds, sorted(binds))
    verify_equal(
        set(binds),
        {
            export,
            tmp_path / "venv",
            tmp_path / "py",
            tool_bin / "claude",
            node_bin / "node",
        },
    )


def test_jail_command_without_network_or_writable_folder(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail_command(
        ["python", "x.py"], [Path("/box")], arms.JailSpace(home=Path("/home/dev"))
    )
    verify("--bind" not in argv)
    verify("--unshare-net" not in argv)
    verify_equal(argv[argv.index("--chdir") + 1], "/")
    closed = arms.jail_command(
        ["python", "x.py"], [], arms.JailSpace(home=Path("/home/dev")), network=False
    )
    verify("--unshare-net" in closed[: closed.index("--")])
    verify_equal(closed[closed.index("--") + 1 :], ["python", "x.py"])
