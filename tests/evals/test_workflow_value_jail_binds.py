"""Tests for `jail_binds`: a bind may never show the hidden home folder.

No test starts a model or a jailed process. `HOME` points into `tmp_path`.
"""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_support import unmask_tmp
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


class Layout:
    """A fake install tree under `tmp_path`, with a home folder at `tmp_path/home`."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self._base = tmp_path
        self.home = tmp_path / "home"
        self.home.mkdir()
        monkeypatch.setenv("HOME", str(self.home))
        unmask_tmp(monkeypatch, tmp_path)

    def assets(self, python: Path, root: Path | None = None) -> arms.Assets:
        """Build assets with a venv under `root` and the interpreter `python`.

        Returns:
            The assets of a run that has no lean plugin.
        """
        top = root or self._base / "venv"
        (top / "bin").mkdir(parents=True, exist_ok=True)
        export = self._base / "export"
        export.mkdir(exist_ok=True)
        return arms.Assets("sha", export, None, None, str(python), top / "bin")


def _tool(path: Path) -> Path:
    """Create an empty file at `path`.

    Returns:
        The same path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def _only_node(monkeypatch: pytest.MonkeyPatch, node: Path) -> None:
    monkeypatch.setattr(shutil, "which", {"node": str(node)}.get)


def test_a_node_at_home_bin_would_show_the_home_folder_and_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout(tmp_path, monkeypatch)
    python = _tool(tmp_path / "py" / "bin" / "python3")
    _only_node(monkeypatch, _tool(lay.home / "bin" / "node"))
    with pytest.raises(HarnessError, match="hidden home") as raised:
        arms.jail_binds(lay.assets(python), "base")
    verify_equal(str(raised.value).count(str(lay.home)), 2)


def test_a_python_at_home_bin_would_show_the_home_folder_and_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout(tmp_path, monkeypatch)
    python = _tool(lay.home / "bin" / "python")
    monkeypatch.setattr(shutil, "which", {}.get)
    with pytest.raises(HarnessError, match="hidden home"):
        arms.jail_binds(lay.assets(python), "base")


def test_a_bind_above_the_home_folder_is_refused_and_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout(tmp_path, monkeypatch)
    python = _tool(tmp_path / "py" / "bin" / "python3")
    _only_node(monkeypatch, _tool(tmp_path / "bin" / "node"))
    with pytest.raises(HarnessError, match="hidden home") as raised:
        arms.jail_binds(lay.assets(python), "base")
    verify(str(raised.value).endswith(f": {tmp_path.resolve()}"), str(raised.value))


def test_a_normal_layout_under_home_binds_the_dedicated_prefixes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout(tmp_path, monkeypatch)
    python = _tool(lay.home / ".local" / "share" / "py" / "bin" / "python3")
    node = _tool(lay.home / ".nvm" / "versions" / "node" / "v1" / "bin" / "node")
    _only_node(monkeypatch, node)
    assets = lay.assets(python, lay.home / "venv")
    expected = {
        lay.home / "venv",
        lay.home / ".local" / "share" / "py",
        node.parent.parent,
    }
    verify_equal(set(arms.jail_binds(assets, "base")), expected)


def test_paths_outside_home_are_still_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = Layout(tmp_path, monkeypatch)
    python = _tool(tmp_path / "usr" / "local" / "bin" / "python3")
    node = _tool(tmp_path / "usr" / "lib" / "node" / "bin" / "node")
    _only_node(monkeypatch, node)
    binds = arms.jail_binds(lay.assets(python), "base")
    verify_equal(
        set(binds),
        {tmp_path / "venv", tmp_path / "usr" / "local", node.parent.parent},
    )
    verify_equal(binds, sorted(binds))
