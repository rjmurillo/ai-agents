"""Containment under a filesystem root, and beside it (issue #8548)."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.github_core import (
    REPO_ROOT_NOT_A_REPO,
    assert_valid_body_file,
    is_allowed_body_file_path,
    is_safe_file_path,
)
from scripts.github_core.validation import _candidate_temp_roots
from tests.lib.expectations import expect, expect_equal

EXIT_CONFIG = 2


@pytest.fixture
def child(tmp_path: Path) -> Path:
    path = tmp_path / "file.txt"
    path.touch()
    return path


@pytest.fixture
def safe(tmp_path: Path) -> Path:
    base = tmp_path / "safe"
    base.mkdir()
    return base


def _link(link: Path, target: Path) -> Path:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip("this host cannot create symlinks")
    return link


def test_explicit_root_contains_itself_and_its_descendants(child: Path):
    # A root already ends in a separator, so adding one matched nothing.
    root = child.resolve().anchor

    expect(is_safe_file_path(str(child), root), "a file under the root was refused")
    expect(is_safe_file_path(root, root), "the root itself was refused")


def test_traversal_stays_blocked_under_a_root(tmp_path: Path):
    path = str(tmp_path / ".." / "file.txt")

    expect(not is_safe_file_path(path, tmp_path.resolve().anchor), "'..' was accepted")


def test_implicit_root_is_not_a_boundary(child: Path):
    # Nobody chose this base. A process in / outside any repository must not
    # have every file on the host count as contained.
    with (
        patch(
            "scripts.github_core.repo.resolve_repo_root",
            return_value=(None, REPO_ROOT_NOT_A_REPO),
        ),
        patch("os.getcwd", return_value=child.resolve().anchor),
    ):
        expect(not is_safe_file_path(str(child)), "an implicit root was used as the base")


@pytest.mark.parametrize("kind", ["blank", "dot", "parent", "link"])
def test_base_that_only_resolves_to_a_root_is_refused(
    child: Path, monkeypatch: pytest.MonkeyPatch, kind: str
):
    # Only a base written as a root counts. The caller did not choose these.
    root = Path(child.resolve().anchor)
    if kind == "link":
        base = str(_link(child.parent / "link", root))
    else:
        first = root / child.resolve().parts[1]
        base = {"blank": "", "dot": ".", "parent": f"{first}/.."}[kind]
    monkeypatch.chdir(root)

    expect_equal(Path(base).resolve(), root)
    expect(not is_safe_file_path(str(child), base), f"base {base!r} was accepted")


def test_path_that_cannot_be_resolved_is_refused(child: Path):
    with patch.object(Path, "resolve", side_effect=OSError("loop")):
        expect(not is_safe_file_path(str(child), str(child.parent)), "it was accepted")


def test_nul_byte_is_refused_for_every_base(tmp_path: Path):
    path = str(tmp_path / "a\x00b")

    for base in (tmp_path.resolve().anchor, str(tmp_path)):
        expect(not is_safe_file_path(path, base), f"NUL was accepted under {base!r}")


def test_parent_of_the_base_is_outside(safe: Path):
    expect(not is_safe_file_path(str(safe.parent), str(safe)), "the parent was accepted")


@pytest.mark.parametrize("suffix", ["", os.sep])
def test_sibling_prefix_is_refused_with_or_without_a_trailing_separator(safe: Path, suffix: str):
    sibling = safe.with_name("safe_evil")
    sibling.touch()

    expect(not is_safe_file_path(str(sibling), f"{safe}{suffix}"), "a sibling was accepted")


def test_symlink_that_leaves_the_base_is_refused(safe: Path, child: Path):
    link = _link(safe / "link.txt", child)

    expect(not is_safe_file_path(str(link), str(safe)), "the link left the base")
    expect(is_safe_file_path(str(link), link.resolve().anchor), "the root holds the target")


def test_temp_root_that_resolves_to_a_root_admits_no_body_file(monkeypatch: pytest.MonkeyPatch):
    # The body-file gate drops a root base, however TMPDIR spells it.
    outside = Path(__file__).resolve()
    root = Path(outside.anchor)
    monkeypatch.setenv("TMPDIR", str(root / outside.parts[1] / ".."))
    with (
        patch("scripts.github_core.validation.body_file_repo_root", return_value=None),
        patch("scripts.github_core.validation._candidate_git_dir_roots", return_value=[]),
    ):
        expect(str(root) in _candidate_temp_roots(), "TMPDIR did not resolve to the root")
        expect(not is_allowed_body_file_path(str(outside)), "a file outside was admitted")


@pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="needs /proc")
def test_body_file_check_refuses_proc_under_an_explicit_root(child: Path):
    assert_valid_body_file(str(child), "/")

    with pytest.raises(SystemExit) as caught:
        assert_valid_body_file("/proc/self/environ", "/")

    expect_equal(caught.value.code, EXIT_CONFIG)
