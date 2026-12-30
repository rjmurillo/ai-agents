"""The sweep reads each file one time and reports each file it cannot read."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_equal, expect_in
from tests.skills.skillopt.change_record.conftest import (
    Check,
    commit,
    git,
    make_record,
    symlink,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def test_an_ignored_file_is_not_swept(repo: Path, check: Check) -> None:
    (repo / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
    (repo / "scratch.md").write_text("hosted workers go first", encoding="utf-8")
    expect_equal(check(make_record())[0], 0)


def test_a_link_to_a_swept_file_or_folder_is_read_once(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("Nothing old.", encoding="utf-8")
    symlink(repo / "link.md", "rule.md")
    symlink(repo / "folder", "docs")
    code, out, _ = check(make_record())
    expect_equal(code, 0)
    expect_in(", 2 files swept", out)


def test_a_link_to_an_ignored_file_is_read(repo: Path, check: Check) -> None:
    (repo / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
    (repo / "scratch.md").write_text("hosted workers go first", encoding="utf-8")
    symlink(repo / "link.md", "scratch.md")
    expect_in("OPEN retired-text link.md:1", check(make_record())[1])


def test_a_link_to_an_excluded_file_is_read(repo: Path, check: Check) -> None:
    (repo / "archive").mkdir()
    (repo / "archive" / "previous.md").write_text("hosted workers go first", encoding="utf-8")
    symlink(repo / "live.md", "archive/previous.md")
    code, out, _ = check(make_record(exclude=["archive"]))
    expect_equal(code, 1)
    expect_in("OPEN retired-text live.md:1", out)
    expect_in("EXCLUDED retired-text archive/previous.md:1", out)
    expect_equal(check(make_record(exclude=["archive", "live.md"]))[0], 0)


@pytest.mark.parametrize(
    "exclude",
    ["archive", "archive/old", "archive/old/a.md"],
)
def test_a_link_to_a_folder_with_excluded_files_is_open(
    repo: Path, check: Check, exclude: str
) -> None:
    (repo / "archive" / "old").mkdir(parents=True)
    (repo / "archive" / "old" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    symlink(repo / "live", "archive")
    code, out, _ = check(make_record(exclude=[exclude]))
    expect_equal(code, 1)
    expect_in("OPEN unreadable live: the link leads to excluded files", out)
    expect_equal(check(make_record(exclude=[exclude, "live"]))[0], 0)


def test_a_link_to_the_root_is_open_when_the_record_excludes_files(
    repo: Path, check: Check
) -> None:
    (repo / "archive").mkdir()
    (repo / "archive" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    symlink(repo / "self", ".")
    expect_in("OPEN unreadable self: the link leads", check(make_record(exclude=["archive"]))[1])
    (repo / "archive" / "a.md").write_text("Nothing old.", encoding="utf-8")
    expect_equal(check(make_record())[0], 0)


def _outside_link(repo: Path) -> str:
    (repo.parent / "outside.md").write_text("hosted workers go first", encoding="utf-8")
    symlink(repo / "link.md", repo.parent / "outside.md")
    return "link.md: the link leaves the repository"


def _broken_link(repo: Path) -> str:
    symlink(repo / "link.md", "gone.md")
    return "link.md: No such file"


def _deleted_file(repo: Path) -> str:
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    commit(repo)
    (repo / "doc.md").unlink()
    return "doc.md: No such file"


def _nested_repository(repo: Path) -> str:
    (repo / "nested").mkdir()
    git(repo / "nested", "init", "-q")
    (repo / "nested" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    commit(repo / "nested")
    return "nested/: a nested repository"


def _linked_folder(repo: Path) -> str:
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    commit(repo)
    (repo / "docs").rename(repo.parent / "docs")
    (repo.parent / "docs" / "a.md").write_text("clean", encoding="utf-8")
    symlink(repo / "docs", repo.parent / "docs")
    return "docs/a.md: its folder is a link"


@pytest.mark.parametrize(
    ("make", "exclude"),
    [
        (_outside_link, "link.md"),
        (_broken_link, "link.md"),
        (_deleted_file, "doc.md"),
        (_nested_repository, "nested"),
    ],
)
def test_what_the_sweep_cannot_read_is_open_unless_excluded(
    repo: Path, check: Check, make: Callable[[Path], str], exclude: str
) -> None:
    item = make(repo)
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in(f"OPEN unreadable {item}", out)
    code, out, _ = check(make_record(exclude=[exclude]))
    expect_equal(code, 0)
    expect_in(f"EXCLUDED unreadable {item}", out)


def test_a_file_behind_a_linked_folder_is_open(repo: Path, check: Check) -> None:
    item = _linked_folder(repo)
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in(f"OPEN unreadable {item}", out)


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs file modes that bind")
def test_a_folder_git_cannot_open_is_open(repo: Path, check: Check) -> None:
    folder = repo / "locked"
    folder.mkdir()
    (folder / "a.md").write_text("hosted workers go first", encoding="utf-8")
    folder.chmod(0)
    try:
        code, out, _ = check(make_record())
        allowed = check(make_record(exclude=["locked"]))
    finally:
        folder.chmod(0o700)
    expect_equal(code, 1)
    expect_in("could not open directory 'locked/'", out)
    expect_equal(allowed[0], 0)


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs file modes that bind")
def test_an_unreadable_file_is_open_not_clean(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "doc.md").chmod(0)
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in("OPEN unreadable doc.md", out)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a named pipe")
def test_a_pipe_is_open_and_does_not_stall_the_sweep(repo: Path, check: Check) -> None:
    os.mkfifo(repo / "pipe.md")
    symlink(repo / "link.md", "pipe.md")
    git(repo, "add", "link.md")
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in("OPEN unreadable link.md: it is not a regular file", out)


def test_a_loop_of_links_is_open(repo: Path, check: Check) -> None:
    symlink(repo / "one.md", "two.md")
    symlink(repo / "two.md", "one.md")
    code, out, _ = check(make_record())
    expect_equal(code, 1)
    expect_in("OPEN unreadable one.md", out)
    expect_in("OPEN unreadable two.md", out)
