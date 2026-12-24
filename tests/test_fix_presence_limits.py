"""Tests for the limits of presence_checker and its calls to git (issue #7897)."""

from __future__ import annotations

import itertools
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation.index_line_endings_git import git_version
from tests.fix_presence_support import BUGGY as _BUGGY
from tests.fix_presence_support import FIXED as _FIXED
from tests.fix_presence_support import PATH as _PATH
from tests.fix_presence_support import Repo, fix_presence, make_repo
from tests.fix_presence_support import expect_fix as _expect
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections import Counter
    from collections.abc import Iterator

Env = dict[str, str]

repo = pytest.fixture(make_repo, name="repo")


# The output of each git call, "" for all but a diff.
def _record_diffs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    outputs: list[str] = []
    run_git = fix_presence.run_git

    def recording_git(path: str, *args: str, timeout: float, env: Env) -> tuple[int, str, str]:
        result = run_git(path, *args, timeout=timeout, env=env)
        outputs.append(result[1] if args[0] == "diff" else "")
        return result

    monkeypatch.setattr(fix_presence, "run_git", recording_git)
    return outputs


def test_file_over_the_size_limit(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fix_presence, "_MAX_FILE_BYTES", 100)
    fix = repo.commit({_PATH: _FIXED})
    _expect(repo, fix, ("present", ""))
    repo.commit({_PATH: _BUGGY})
    _expect(repo, fix, ("unknown", "file-too-large"))


# The head's own attributes must not lift the limit.
@pytest.mark.parametrize("attributes", ["", "* diff\n"])
def test_another_file_over_the_size_limit_is_not_searched(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, attributes: str
) -> None:
    text = "the signed reader checks every single field\n"
    fix = repo.commit({"doc.md": text, ".gitattributes": attributes})
    repo.commit({"doc.md": None, "big.md": text + "filler\n" * 200})
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")
    monkeypatch.setattr(fix_presence, "_MAX_FILE_BYTES", 1000)
    _expect(repo, fix, ("absent", "thread-path-deleted"), "doc.md")


# The name of a small file can match a directory of big files that it replaced.
def test_a_directory_that_became_a_file_is_not_read(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fix_presence, "_MAX_FILE_BYTES", 1000)
    fix = repo.commit({"doc.md": _FIXED[:500], "lib/big.txt": "filler\n" * 200})
    repo.commit({"doc.md": None, "lib/big.txt": None})
    (repo.root / "lib").rmdir()
    repo.commit({"lib": "one small file\n"})
    outputs = _record_diffs(monkeypatch)
    _expect(repo, fix, ("absent", "thread-path-deleted"), "doc.md")
    expect("one small file" in outputs[-1], "the new file was not read")
    expect("filler" not in outputs[-1], "the old directory was read")


def test_attributes_do_not_hide_a_move(repo: Repo) -> None:
    text = "the signed reader checks every single field\n"
    fix = repo.commit({"doc.md": text, ".gitattributes": "* -diff\n"})
    repo.commit({"doc.md": None, "kept.md": text})
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")


def test_no_comparison_starts_after_the_time_budget(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    fix = repo.commit({_PATH: _FIXED})
    _expect(repo, fix, ("present", ""))
    monkeypatch.setattr(fix_presence, "_BUDGET_SECONDS", 0)
    _expect(repo, fix, ("unknown", "time-budget-spent"))


# Ten slow seconds for each git call use up the budget inside one comparison.
def test_the_time_budget_holds_inside_a_comparison(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _BUGGY})
    now = [0.0]
    limits: list[float] = []
    run_git = fix_presence.run_git

    def slow_git(path: str, *args: str, timeout: float, env: Env) -> tuple[int, str, str]:
        limits.append(timeout)
        now[0] += 10
        return run_git(path, *args, timeout=timeout, env=env)

    monkeypatch.setattr(fix_presence, "run_git", slow_git)
    monkeypatch.setattr(fix_presence, "time", SimpleNamespace(monotonic=lambda: now[0]))
    _expect(repo, fix, ("unknown", "time-budget-spent"))
    expect_equal(limits, [30, 20, 10])


def test_a_git_timeout_reports_the_budget(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    fix = repo.commit({_PATH: _FIXED})
    now = [0.0]

    def stuck_git(_path: str, *_args: str, timeout: float, env: Env) -> tuple[int, str, str]:
        expect_equal(env["GIT_NO_LAZY_FETCH"], "1")
        now[0] += timeout
        return -1, "", "git rev-list timed out"

    monkeypatch.setattr(fix_presence, "run_git", stuck_git)
    monkeypatch.setattr(fix_presence, "time", SimpleNamespace(monotonic=lambda: now[0]))
    _expect(repo, fix, ("unknown", "time-budget-spent"))


# A pull request can name one big blob many times, so one diff must not hold them all.
def test_other_files_are_read_in_batches(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    text = "the signed reader checks every single field\n"
    fix = repo.commit({"doc.md": text})
    others: dict[str, str | bytes | None] = {f"n{number}.txt": "x\n" for number in range(4)}
    repo.commit({"doc.md": None, **others, "z.md": text})
    batches: list[int] = []
    run_git = fix_presence.run_git

    def counting_git(path: str, *args: str, timeout: float, env: Env) -> tuple[int, str, str]:
        if "-U0" in args:
            batches.append(sum(arg.startswith(":(top,literal)") for arg in args))
        return run_git(path, *args, timeout=timeout, env=env)

    monkeypatch.setattr(fix_presence, "run_git", counting_git)
    monkeypatch.setattr(fix_presence, "_FILES_PER_DIFF", 2)
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")
    expect_equal(batches, [2, 2, 1])


# Together these diffs pass the limit on one git output, and that would hide the revert.
def test_big_rewrites_of_other_files_do_not_hide_a_revert(repo: Repo) -> None:
    def rewrite(word: str) -> dict[str, str | bytes | None]:
        return {f"big{number}.txt": f"{word} {'x' * 1000}\n" * 1000 for number in range(20)}

    repo.commit(rewrite("old"))
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _BUGGY + "# a later note\n", **rewrite("new")})
    _expect(repo, fix, ("absent", "change-not-at-head"))


def test_a_form_feed_does_not_end_an_added_line(repo: Repo) -> None:
    text = "\x0cthe signed reader checks every single field\n"
    fix = repo.commit({"a.txt": text})
    repo.commit({"a.txt": None, "b.txt": text})
    _expect(repo, fix, ("present", "moved-to-another-file"), "a.txt")


def test_a_carriage_return_does_not_end_an_added_line(repo: Repo) -> None:
    text = "start\rthe signed reader checks every single field\n"
    fix = repo.commit({"a.txt": text})
    repo.commit({"a.txt": None, "b.txt": text})
    _expect(repo, fix, ("present", "moved-to-another-file"), "a.txt")


# The user's own diff settings must not hide a move or change the text.
def test_the_diff_settings_of_the_user_do_not_count(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "the signed reader checks every single field\n"
    fix = repo.commit({"doc.md": text, ".gitattributes": "*.md diff=quiet\n"})
    repo.commit({"doc.md": None, "kept.md": text})
    settings = {
        "diff.external": "true",
        "diff.quiet.textconv": "true",
        "diff.renames": "copies",
        "color.ui": "always",
    }
    for name, value in settings.items():
        repo.git("config", name, value)
    monkeypatch.setenv("GIT_LITERAL_PATHSPECS", "1")
    monkeypatch.setenv("GIT_ICASE_PATHSPECS", "1")
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")


# Git refuses a short name that a commit shares with a blob, unless it must be a commit.
def test_a_short_sha_that_a_blob_shares(repo: Repo) -> None:
    parent = repo.commit({f"pool/{number}.txt": f"blob {number}\n" for number in range(4000)})
    listed = repo.git("ls-tree", "-r", "--format=%(objectname)", parent, "pool/")
    shared = {blob[:4] for blob in listed.splitlines()}
    repo.commit({_PATH: _FIXED})
    fixes = (
        repo.git("commit-tree", "HEAD^{tree}", "-p", parent, "-m", f"fix {number}")
        for number in itertools.count()
    )
    fix = next(sha for sha in fixes if sha[:4] in shared)
    repo.git("reset", "-q", "--hard", fix)
    repo.commit({_PATH: _BUGGY})
    _expect(repo, fix[:4], ("absent", "file-back-to-before-fix"))


def test_a_move_is_found_from_a_subdirectory(repo: Repo) -> None:
    text = "the signed reader checks every single field\n"
    fix = repo.commit({"doc.md": text})
    repo.commit({"doc.md": None, "other/kept.md": text})
    repo.git("config", "diff.relative", "true")
    check = fix_presence.presence_checker(repo.head, str(repo.root / "src"))
    expect_equal(check(fix, "doc.md"), ("present", "moved-to-another-file"))


# A small file must not lend its size to a directory of big files with a similar name.
@pytest.mark.skipif(sys.platform != "linux", reason="needs file names of any bytes")
@pytest.mark.parametrize(
    ("small", "big"), [("a\rb", "a\nb/big.txt"), ("a\udcff", "a\ufffd/big.txt")]
)
def test_a_name_reaches_git_unchanged(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, small: str, big: str
) -> None:
    monkeypatch.setattr(fix_presence, "_MAX_FILE_BYTES", 1000)
    fix = repo.commit({"doc.md": _FIXED[:500]})
    repo.commit({"doc.md": None, small: "one small file\n", big: "filler\n" * 200})
    outputs = _record_diffs(monkeypatch)
    _expect(repo, fix, ("absent", "thread-path-deleted"), "doc.md")
    expect("one small file" in outputs[-1], "the small file was not read")
    expect("filler" not in outputs[-1], "the big file was read")


# Pull requests with many files spent the whole time budget on repeated work.
def test_other_files_do_not_repeat_the_work_on_the_fix(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: None})
    seen: list[str] = []
    count_lines = fix_presence._lines

    def recording_lines(text: str) -> Counter[str]:
        seen.append(text)
        return count_lines(text)

    monkeypatch.setattr(fix_presence, "_lines", recording_lines)
    counts = []
    for number in (1, 9):
        repo.commit({f"n{number}-{index}.txt": f"note {index}\n" for index in range(number)})
        seen.clear()
        _expect(repo, fix, ("absent", "thread-path-deleted"))
        counts.append(seen.count(_FIXED))
    expect_equal(counts[0], counts[1])


@pytest.mark.skipif(
    git_version(Path.cwd()) < (2, 45), reason="git before 2.45 ignores GIT_NO_LAZY_FETCH"
)
def test_a_partial_clone_fetches_nothing(repo: Repo, tmp_path: Path) -> None:
    fix = repo.commit({_PATH: _FIXED})
    head = repo.commit({_PATH: _BUGGY})
    repo.git("config", "uploadpack.allowFilter", "true")
    repo.git("config", "uploadpack.allowAnySHA1InWant", "true")
    clone = tmp_path / "partial"
    repo.git("clone", "-q", "--filter=blob:none", repo.root.as_uri(), str(clone))
    packs = sorted(clone.glob(".git/objects/pack/*"))
    check = fix_presence.presence_checker(head, str(clone))
    expect_equal(check(fix, _PATH), ("unknown", "blob-not-in-clone"))
    later = repo.commit({_PATH: _FIXED})
    comments = {"nodes": [{"body": f"Fixed in {later}."}]}
    thread = {"id": "T", "isResolved": True, "path": _PATH, "comments": comments}
    fixes = fix_presence.summarize_thread_fixes([thread], head, str(clone))
    expect_equal(fixes["UnknownReasons"], {"missing-object": 1})
    expect_equal(sorted(clone.glob(".git/objects/pack/*")), packs)


# Each level names the one below ten times, so nine small trees list a billion paths.
def test_a_tree_that_repeats_itself_is_not_listed(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    fix = repo.commit({_PATH: _FIXED})
    level = repo.git("rev-parse", "HEAD:src")
    raw = repo.root / "tree.raw"
    for _ in range(9):
        entries = (b"40000 d%d\0" % number + bytes.fromhex(level) for number in range(10))
        raw.write_bytes(b"".join(entries))
        level = repo.git("hash-object", "-w", "-t", "tree", str(raw))
    head = repo.git("commit-tree", level, "-p", fix, "-m", "bomb")
    monkeypatch.setattr(sys.modules["git_process"], "_MAX_OUTPUT_BYTES", 1_000_000)
    verdict, detail = fix_presence.presence_checker(head, str(repo.root))(fix, _PATH)
    expect_equal(verdict, "unknown")
    expect_equal(detail, "git-error: git ls-tree printed more than 1000000 bytes")


# The search of each file's text counts against the budget, not only the git calls.
def test_the_time_budget_holds_between_files(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _BUGGY, "other.txt": "other\n"})
    now = [0.0]

    def slow_texts(_diff: str) -> Iterator[str]:
        for text in ("one", "two"):
            now[0] += 20
            yield text

    monkeypatch.setattr(fix_presence, "_added_text_by_file", slow_texts)
    monkeypatch.setattr(fix_presence, "time", SimpleNamespace(monotonic=lambda: now[0]))
    _expect(repo, fix, ("unknown", "time-budget-spent"))
