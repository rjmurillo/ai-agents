"""Tests for the runtime binds of the jail: the CLIs, node, and the interpreter (R12-3, CR4).

A bind must not restore a masked folder and must not show the shared content of the hidden
home. The argv tests run everywhere. The last test starts a real bubblewrap jail and is
skipped where `bwrap` cannot start one. `HOME` points into `tmp_path`.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_attempts, wv_jail
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_support import unmask_tmp
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="the jail is Linux only and the tests make symlinks"
)

LIMIT = 30
TRUE = Path(os.sep, "usr", "bin", "true")
REAL_BWRAP = shutil.which("bwrap")


class Layout(NamedTuple):
    """A fake home under `tmp_path`, a venv outside it, and a safe interpreter."""

    base: Path
    home: Path
    masked: Path
    monkeypatch: pytest.MonkeyPatch
    python: Path

    @classmethod
    def build(cls, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Layout:
        """Make the fake home, point `HOME` at it, and unmask the temp folder.

        Returns:
            The layout under `tmp_path`.
        """
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        masked = unmask_tmp(monkeypatch, tmp_path)
        python = elf(home / ".local" / "share" / "py" / "bin" / "python3")
        return cls(tmp_path, home, masked, monkeypatch, python)

    def assets(self) -> arms.Assets:
        """Build assets whose venv is `base/venv` and whose interpreter is `self.python`.

        Returns:
            The assets of a run with no lean plugin.
        """
        (self.base / "venv" / "bin").mkdir(parents=True, exist_ok=True)
        (self.base / "export").mkdir(exist_ok=True)
        return arms.Assets(
            "sha", self.base / "export", None, None, str(self.python), self.base / "venv" / "bin"
        )

    def on_path(self, **tools: Path) -> None:
        """Make `shutil.which` find only the named tools, and the real `bwrap`."""
        found = {name: str(path) for name, path in tools.items()}
        found["bwrap"] = REAL_BWRAP or ""
        self.monkeypatch.setattr(shutil, "which", lambda name: found.get(name) or None)


def elf(path: Path) -> Path:
    """Create a file that starts with the ELF magic at `path`.

    Returns:
        The same path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(wv_jail.ELF_MAGIC + b"\0" * 16)
    return path


def script(path: Path) -> Path:
    """Create a script file at `path`.

    Returns:
        The same path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/usr/bin/env node\n", encoding="utf-8")
    return path


def test_a_flat_local_bin_node_binds_the_file_and_not_the_shared_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    node = elf(lay.home / ".local" / "bin" / "node")
    lay.on_path(node=node)
    binds = arms.jail_binds(lay.assets(), "base")
    verify(node in binds, "the node file is not bound")
    shared = {lay.home / ".local", lay.home / ".local" / "bin", lay.home}
    verify(not shared & set(binds), f"a shared folder is bound: {binds}")


def test_a_flat_claude_link_binds_the_link_and_its_target_file_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    target = elf(lay.home / ".local" / "share" / "claude" / "versions" / "2.1.0")
    link = lay.home / ".local" / "bin" / "claude"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    lay.on_path(claude=link)
    binds = arms.jail_binds(lay.assets(), "base")
    verify({link, target} <= set(binds), f"claude binds are {binds}")
    verify(not {lay.home / ".local", lay.home / ".local" / "bin"} & set(binds), str(binds))


def test_a_flat_local_bin_script_cli_is_refused_with_its_shared_prefix_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    real = script(lay.home / ".local" / "lib" / "node_modules" / "codex" / "bin" / "codex.js")
    link = lay.home / ".local" / "bin" / "codex"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    lay.on_path(codex=link)
    with pytest.raises(HarnessError, match=r"codex needs its install prefix .*\.local"):
        arms.jail_binds(lay.assets(), "base")


def test_a_flat_local_bin_interpreter_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    lay = lay._replace(python=elf(lay.home / ".local" / "bin" / "python3"))
    lay.on_path()
    with pytest.raises(HarnessError, match="check interpreter needs its install prefix"):
        arms.jail_binds(lay.assets(), "base")


def test_a_node_under_a_masked_folder_is_refused_and_the_mask_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    node = elf(lay.masked / "bin" / "node")
    lay.on_path(node=node)
    with pytest.raises(HarnessError, match="restore the masked folder") as raised:
        arms.jail_binds(lay.assets(), "base")
    verify(str(lay.masked) in str(raised.value), str(raised.value))


def test_a_node_at_the_real_tmp_mask_is_refused_with_the_default_masks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No `unmask_tmp`: the jail masks the real `/tmp`, `/var/tmp`, and `/run`.
    folder = Path(tempfile.mkdtemp(prefix="wv-bind-test-", dir=os.sep + "tmp"))
    try:
        node = elf(folder / "bin" / "node")
        monkeypatch.setattr(shutil, "which", lambda name: str(node) if name == "node" else None)
        assets = arms.Assets(
            "sha", tmp_path, None, None, sys.executable, Path(sys.executable).parent
        )
        with pytest.raises(HarnessError, match="restore the masked folder") as raised:
            arms.jail_binds(assets, "base")
        verify(f"{os.sep}tmp: {node}" in str(raised.value), str(raised.value))
    finally:
        node.unlink()
        node.parent.rmdir()
        folder.rmdir()


def test_a_bind_above_a_masked_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    nested = tmp_path / "up" / "masked"
    monkeypatch.setattr(wv_jail, "JAIL_HIDDEN", (str(nested),))
    nested.mkdir(parents=True)
    lay.on_path()
    assets = lay.assets()._replace(venv_bin=tmp_path / "up" / "bin")
    (tmp_path / "up" / "bin").mkdir()
    with pytest.raises(HarnessError, match="restore the masked folder"):
        arms.jail_binds(assets._replace(venv_bin=tmp_path / "up" / "masked" / "bin"), "base")


def test_a_dedicated_nvm_prefix_still_binds_whole_for_a_script_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    prefix = lay.home / ".nvm" / "versions" / "node" / "v1"
    real = script(prefix / "lib" / "node_modules" / "codex" / "bin" / "codex.js")
    link = prefix / "bin" / "codex"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    node = elf(prefix / "bin" / "node")
    lay.on_path(codex=link, node=node)
    binds = arms.jail_binds(lay.assets(), "base")
    verify(prefix in binds, f"the dedicated prefix is not bound: {binds}")
    verify(lay.home not in binds, "the home is bound")


def test_a_script_cli_that_resolves_outside_its_prefix_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    prefix = lay.home / ".nvm" / "versions" / "node" / "v1"
    real = script(lay.home / "elsewhere" / "pkg" / "bin" / "codex.js")
    link = prefix / "bin" / "codex"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    lay.on_path(codex=link)
    with pytest.raises(HarnessError, match="outside its prefix"):
        arms.jail_binds(lay.assets(), "base")


def test_a_missing_file_and_a_folder_are_not_elf(tmp_path: Path) -> None:
    verify(not wv_jail.is_elf(tmp_path / "missing"), "a missing file was ELF")
    verify(not wv_jail.is_elf(tmp_path), "a folder was ELF")
    verify(wv_jail.is_elf(elf(tmp_path / "bin")), "an ELF file was not ELF")


def test_a_script_cli_outside_a_bin_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    odd = script(lay.home / "opt" / "tools" / "x" / "scripts" / "codex")
    lay.on_path(codex=odd)
    with pytest.raises(HarnessError, match="not in the bin folder"):
        arms.jail_binds(lay.assets(), "base")


def test_bind_errors_names_each_refused_arm_and_is_empty_for_a_safe_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    lay.on_path()
    verify_equal(wv_attempts.bind_errors(lay.assets(), ["base", "toolkit", "base"]), [])
    lay = lay._replace(python=elf(lay.home / ".local" / "bin" / "python3"))
    lines = wv_attempts.bind_errors(lay.assets(), ["toolkit", "base", "base"])
    verify_equal(len(lines), 2)
    verify(lines[0].startswith("arm base: ") and lines[1].startswith("arm toolkit: "), str(lines))
    verify(all("shared folder" in line for line in lines), str(lines))


def _bwrap_works() -> bool:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return False
    done = proc.run(
        [bwrap, "--ro-bind", "/", "/", "true"], Path.cwd(), dict(os.environ), limit=LIMIT
    )
    return done.returncode == 0


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")
def test_a_real_jail_runs_a_flat_local_bin_tool_and_shows_nothing_else_of_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout.build(tmp_path, monkeypatch)
    tool = lay.home / ".local" / "bin" / "mytool"
    tool.parent.mkdir(parents=True)
    shutil.copy2(TRUE, tool)
    (lay.home / ".local" / "bin" / "secret-tool").write_text("host secret\n", encoding="utf-8")
    (lay.home / ".local" / "share").mkdir(exist_ok=True)
    (lay.home / ".local" / "share" / "other.txt").write_text("other\n", encoding="utf-8")
    lay.on_path(node=tool)
    (tmp_path / "sb" / "work").mkdir(parents=True)
    lay.masked.mkdir()
    binds = arms.jail_binds(lay.assets(), "base")
    seen = f"cd {lay.home} && {tool} && echo ran; ls -A .local .local/bin .local/share 2>&1"
    launch = arms.jail(
        arms.Launch(["sh", "-c", seen], dict(os.environ), None, None),
        tmp_path / "sb",
        binds,
        home=lay.home,
    )
    done = proc.run(launch.argv, tmp_path, launch.env, limit=LIMIT)
    out = done.stdout
    verify("ran" in out, f"the bound tool did not run: {done.stdout!r} {done.stderr!r}")
    verify("mytool" in out, out)
    verify("secret-tool" not in out and "other.txt" not in out, out)
    verify_equal(done.returncode, 0)
