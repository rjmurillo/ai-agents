"""Tests for the reader of the prose a pull request changes (issue #8342)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.ci import vernacular_diff as reader
from scripts.ci.vernacular_rules import EXIT_CONFIG, VernacularError
from scripts.maintenance.prune_branch_config import GitError
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "old.md").write_bytes(b"one\ntwo\nthree\nfour\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "tag", "base")
    return root


def _read(repo: Path, files: dict[str, bytes]) -> list[reader.Change]:
    for name, content in files.items():
        (repo / name).write_bytes(content)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    return reader.read_changes(repo, "base", "HEAD")


def test_a_changed_file_is_read_whole_with_its_changed_lines(repo: Path) -> None:
    (change,) = _read(repo, {"old.md": b"one\nTWO\nthree\nfour\nfive"})
    expect_equal(change, ("old.md", "one\nTWO\nthree\nfour\nfive", {2, 5}))


def test_files_come_in_path_order_and_only_prose_counts(repo: Path) -> None:
    changes = _read(repo, {"b.MD": b"x\n", "a b.tmpl": b"x\n", "c.py": b"x\n", "\u00e9.md": b"x\n"})
    expect_equal([change.path for change in changes], ["a b.tmpl", "b.MD", "\u00e9.md"])


@pytest.mark.parametrize(
    "line",
    [
        b"++ /dev/null",
        b"++ b/tests/other.md",
        "x\u2028+++ /dev/null".encode(),
        b"x\r+++ /dev/null",
        b"@@ -0,0 +1,9999999999 @@",
        b"x\x0c@@ -1 +1 @@",
        b"\\ No newline at end of file",
    ],
)
def test_text_that_looks_like_a_diff_stays_text(repo: Path, line: bytes) -> None:
    (change,) = _read(repo, {"old.md": line + b"\ntwo\nA new line.\nfour\n"})
    expect_equal((change.path, change.lines), ("old.md", {1, 3}))
    expect(change.text.endswith("\ntwo\nA new line.\nfour"), repr(change.text))


def test_an_attribute_or_a_null_byte_does_not_hide_a_file(repo: Path) -> None:
    changes = _read(repo, {".gitattributes": b"*.md -diff\n", "a.md": b"x\n", "b.md": b"\0\nx\n"})
    expect_equal(
        [(change.path, change.lines) for change in changes], [("a.md", {1}), ("b.md", {1, 2})]
    )


def test_carriage_returns_do_not_shift_a_line(repo: Path) -> None:
    (change,) = _read(repo, {"a.md": b"one\rtwo\r\nthree\r\n"})
    expect_equal((change.text, change.lines), ("one two\nthree", {1, 2}))


def test_a_deletion_and_a_rename_change_no_line(repo: Path) -> None:
    git(repo, "mv", "old.md", "new.md")
    expect_equal(_read(repo, {}), [])
    git(repo, "tag", "-f", "base")
    git(repo, "rm", "-q", "new.md")
    expect_equal(_read(repo, {}), [])


def test_a_rename_from_another_suffix_changes_only_the_edited_line(repo: Path) -> None:
    text = b"one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n"
    _read(repo, {"notes.txt": text})
    git(repo, "tag", "-f", "base")
    git(repo, "mv", "notes.txt", "notes [1].md")
    expect_equal(_read(repo, {}), [])
    (change,) = _read(repo, {"notes [1].md": text + b"nine\n"})
    expect_equal((change.path, change.lines), ("notes [1].md", {9}))


def test_a_byte_order_mark_is_not_text(repo: Path) -> None:
    (change,) = _read(repo, {"a.md": b"\xef\xbb\xbf```\ncode\n```\n"})
    expect_equal(change.text, "```\ncode\n```")


@pytest.mark.parametrize("name", ["tests\\a.md", " lead.md", 'q"uote.md', "tab\there.md"])
def test_a_file_keeps_its_exact_name(repo: Path, name: str) -> None:
    (change,) = _read(repo, {name: b"x\n"})
    expect_equal(change.path, name)
    expect(reader.in_scope(change.path, set()), name)


def test_a_shorter_file_changes_no_line(repo: Path) -> None:
    expect_equal(_read(repo, {"old.md": b"one\nfour\n"}), [])


def test_the_git_settings_of_the_checkout_do_not_matter(repo: Path) -> None:
    for name in ("diff.noprefix", "diff.mnemonicPrefix", "diff.suppressBlankEmpty"):
        git(repo, "config", name, "true")
    (change,) = _read(repo, {"old.md": b"one\n\nthree\nfour\nfive\n"})
    expect_equal((change.path, change.lines), ("old.md", {2, 5}))


def test_a_git_that_fails_or_cannot_run_exits_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(VernacularError, match="git diff failed") as caught:
        reader.read_changes(repo, "none", "HEAD")
    expect(caught.value.code == EXIT_CONFIG, "wrong exit code")

    def fail(*args: str | Path) -> None:
        raise GitError(args)

    monkeypatch.setattr(reader, "run_git", fail)
    with pytest.raises(VernacularError) as caught:
        reader.read_changes(repo, "base", "HEAD")
    expect(caught.value.code == EXIT_CONFIG, "wrong exit code")


def test_git_error_text_stays_on_one_line(repo: Path) -> None:
    # Git repeats a name from the pull request, and it keeps the line break.
    with pytest.raises(VernacularError) as caught:
        reader.templated_skills(repo, "HEAD:x\n::error::forged")
    expect("\n" not in str(caught.value) and "x\\n::error" in str(caught.value), str(caught.value))


@pytest.mark.parametrize(
    "path",
    [
        "docs/guide.md",
        "templates/skills/x.SKILL.md.tmpl",
        "src/claude/skills/y/SKILL.md",
        "src/muse/README.md",
        "src/vs-code-agents/copilot-instructions.md",
        "src/hermes/README.md",
    ],
)
def test_authored_prose_is_in_scope(path: str) -> None:
    expect(reader.in_scope(path, {"x"}), path)


@pytest.mark.parametrize(
    "path",
    [
        "src/claude/skills/x/SKILL.md",
        ".claude/skills/x/SKILL.md",
        "src/muse/skills/y/references/a.md",
        "src/vs-code-agents/qa.agent.md",
        "src/hermes/project-toolkit-quality/skills/y/SKILL.md",
        ".project-toolkit/architecture/README.md",
        "tests/fixtures/a.md",
    ],
)
def test_a_copy_or_a_sample_is_out_of_scope(path: str) -> None:
    expect(not reader.in_scope(path, {"x"}), path)
