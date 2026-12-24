"""Tests for the fixture files the harness puts in a workspace (issue #7877).

No process starts here. `test_claude_skill_harness_tools.py` covers whole runs.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval import test_claude_skill_harness as shared
from tests.eval import test_claude_skill_harness_tools as runs
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

MODULE = sys.modules["_claude_skill_harness.run"].workspace
skill_dir = shared.skill_dir
fixture_dir = runs.fixture_dir

INSTALLED = ".claude/skills/demo"


def _plant_link(link: Path, target: Path) -> None:
    """Create a link, or skip where links need a privilege."""
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks need a privilege this platform lacks")


def _fill(tmp_path: Path, prepare: Callable[[Path], None], skill: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    MODULE.workspace_filler(prepare, skill, "demo")(workspace)
    return workspace


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
@pytest.mark.parametrize("mode", [0o777, 0o555])
def test_the_workspace_stays_private(fixture_dir: Path, skill_dir: Path, mode: int) -> None:
    """The copy takes the fixture's mode. A read-only one would also stop the skill copy."""
    fixture_dir.chmod(mode)
    workspace = _fill(fixture_dir.parent, MODULE.fixture_installer(fixture_dir), skill_dir)
    expect_equal(stat.S_IMODE(workspace.stat().st_mode), stat.S_IRWXU)
    expect_equal([(workspace / INSTALLED / "SKILL.md").is_file()], [True])


@pytest.mark.parametrize("name", ["notes.md", ".claude"])
def test_refuses_a_fixture_link_that_leaves_the_workspace(
    fixture_dir: Path, skill_dir: Path, name: str
) -> None:
    """A `.claude` link would send the skill copy to the link's target."""
    outside = fixture_dir.parent / "outside"
    outside.mkdir()
    _plant_link(fixture_dir / name, outside)
    install = MODULE.fixture_installer(fixture_dir)
    with pytest.raises(RuntimeError, match=f"no target in the workspace: {name}"):
        _fill(fixture_dir.parent, install, skill_dir)
    expect_equal(list(outside.iterdir()), [])


@pytest.mark.parametrize("target", ["../sibling.md", "absent.md"])
def test_refuses_a_fixture_link_with_no_target_in_the_copy(
    fixture_dir: Path, skill_dir: Path, target: str
) -> None:
    """The copy leaves a sibling of the fixture behind. `absent.md` never existed."""
    (fixture_dir.parent / "sibling.md").write_text("x\n", encoding="utf-8")
    _plant_link(fixture_dir / "notes.md", Path(target))
    install = MODULE.fixture_installer(fixture_dir)
    with pytest.raises(RuntimeError, match=r"no target in the workspace: notes\.md"):
        _fill(fixture_dir.parent / "elsewhere", install, skill_dir)


def test_a_link_that_stays_inside_is_usable(
    fixture_dir: Path, skill_dir: Path, tmp_path: Path
) -> None:
    _plant_link(fixture_dir / "inner.md", Path("CLAUDE.md"))
    _plant_link(skill_dir / "inner.md", Path("SKILL.md"))
    workspace = _fill(tmp_path, MODULE.fixture_installer(fixture_dir), skill_dir)
    for folder, name in (("", "CLAUDE.md"), (INSTALLED, "SKILL.md")):
        copied = (workspace / folder / "inner.md").read_text(encoding="utf-8")
        expect_equal(copied, (workspace / folder / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
def test_refuses_a_fixture_that_carries_project_settings(
    fixture_dir: Path, skill_dir: Path, tmp_path: Path, name: str
) -> None:
    (fixture_dir / ".claude").mkdir()
    (fixture_dir / ".claude" / name).write_text("{}", encoding="utf-8")
    prepare = MODULE.fixture_installer(fixture_dir)
    with pytest.raises(RuntimeError, match="carries project settings"):
        _fill(tmp_path, prepare, skill_dir)


def test_a_prepare_failure_is_a_runtime_error(skill_dir: Path, tmp_path: Path) -> None:
    def broken(_workspace: Path) -> None:
        raise PermissionError

    with pytest.raises(RuntimeError, match="could not prepare the workspace: PermissionError"):
        _fill(tmp_path, broken, skill_dir)


def test_refuses_a_missing_fixture_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fixture directory does not exist"):
        MODULE.fixture_installer(tmp_path / "absent")
