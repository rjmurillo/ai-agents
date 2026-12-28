"""Relative paths that both hand-maintained ``lib/paths.py`` copies must judge alike.

``tests/test_paths.py`` covers how the module resolves the paths it accepts.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

from tests.lib.expectations import expect_equal

REPO_ROOT = Path(__file__).resolve().parents[1]
# No generator writes the Copilot copy, so a fix to one file can miss the other.
COPIES = [
    pytest.param(REPO_ROOT / ".claude" / "lib" / "paths.py", id="claude"),
    pytest.param(REPO_ROOT / "src" / "copilot-cli" / "lib" / "paths.py", id="copilot"),
]


@pytest.fixture(params=COPIES)
def each_paths(request: pytest.FixtureRequest):
    spec = importlib.util.spec_from_file_location("paths_copy_under_test", request.param)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {request.param}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Every form below can discard part of the base when Windows joins it. The last
# two do so only on Python before 3.12. The host that runs the test does not matter.
_WINDOWS_ANCHORED = [
    "C:foo",
    "c:foo/bar",
    "C:",
    "C:\\foo",
    "C:/foo",
    "\\foo",
    "\\\\srv\\share\\foo",
    "./D:foo",
    "logs/D:foo",
]


@pytest.mark.parametrize("bad", _WINDOWS_ANCHORED)
def test_skill_resource_rejects_windows_anchored_relpath(each_paths, bad: str) -> None:
    with pytest.raises(ValueError, match="must be relative"):
        each_paths.resolve_skill_resource("review", bad)


@pytest.mark.parametrize("bad", _WINDOWS_ANCHORED)
def test_skill_resource_rejects_windows_anchored_skill(each_paths, bad: str) -> None:
    with pytest.raises(ValueError, match="must be relative"):
        each_paths.resolve_skill_resource(bad, "SKILL.md")


@pytest.mark.parametrize("bad", _WINDOWS_ANCHORED)
def test_artifact_dir_rejects_windows_anchored_subdir(each_paths, bad: str) -> None:
    with pytest.raises(ValueError, match="must be relative"):
        each_paths.artifact_dir(bad)


@pytest.mark.parametrize("bad", ["foo\x00bar", "\x00", "foo/\x00", Path("foo\x00bar")])
def test_relpath_rejects_nul_byte(each_paths, bad: str | Path) -> None:
    with pytest.raises(ValueError, match="NUL"):
        each_paths.resolve_skill_resource("review", bad)
    with pytest.raises(ValueError, match="NUL"):
        each_paths.artifact_dir(bad)


def test_skill_name_rejects_nul_byte(each_paths) -> None:
    with pytest.raises(ValueError, match="NUL"):
        each_paths.resolve_skill_resource("rev\x00iew", "SKILL.md")


@pytest.mark.parametrize("ok", ["pr:123", "logs/pr:123", "a.b/c", Path("scripts/s.py")])
def test_relpath_keeps_relative_names_that_have_no_drive(
    each_paths, ok: str | Path, tmp_path: Path
) -> None:
    # A colon is a drive mark only after a single leading character.
    root = each_paths.artifact_dir("x", base=tmp_path).parent
    expect_equal(each_paths.artifact_dir(ok, base=tmp_path), root / ok)


@pytest.mark.parametrize("bad", ["..\\..\\x", "logs\\..\\..\\x"])
def test_relpath_rejects_backslash_traversal_on_every_host(each_paths, bad: str) -> None:
    with pytest.raises(ValueError, match=r"'\.\.'"):
        each_paths.artifact_dir(bad)


def test_relpath_checks_the_path_of_any_path_like_object(each_paths, tmp_path: Path) -> None:
    # str(DirEntry) is a repr, so a check on it would miss the absolute path.
    (tmp_path / "x").touch()
    with os.scandir(tmp_path) as entries:
        entry = next(entries)
    with pytest.raises(ValueError, match="must be relative"):
        each_paths.resolve_skill_resource("review", entry)


@pytest.mark.parametrize("bad", ["a/b", "review/references"])
def test_skill_name_rejects_more_than_one_directory(each_paths, bad: str) -> None:
    with pytest.raises(ValueError, match="single directory"):
        each_paths.resolve_skill_resource(bad, "SKILL.md")
