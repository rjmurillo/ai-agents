"""Tests for presence_checker on real repositories (issue #7897).

The comments name the acceptance criteria of the issue as 7897-A1 to 7897-A4.
The status that the two readers report is tested in test_fix_presence_reports.py.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest

from tests.fix_presence_support import BUGGY as _BUGGY
from tests.fix_presence_support import FILLER as _FILLER
from tests.fix_presence_support import FIXED as _FIXED
from tests.fix_presence_support import PATH as _PATH
from tests.fix_presence_support import Repo, fix_presence, make_repo
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

repo = pytest.fixture(make_repo, name="repo")


def _check(repo: Repo, sha: str, path: str | None = _PATH) -> tuple[str, str]:
    return fix_presence.presence_checker(repo.head, str(repo.root))(sha, path)


def _expect(repo: Repo, sha: str, verdict: tuple[str, str], path: str | None = _PATH) -> None:
    expect_equal(_check(repo, sha, path), verdict)


# 7897-A3.
def test_fix_present_when_later_commits_touch_other_lines(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: "import sys\n" + _FIXED})
    _expect(repo, fix, ("present", ""))


def test_fix_present_when_the_file_is_untouched_since(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({"README.md": "new\n"})
    _expect(repo, fix, ("present", ""))


def test_fix_reverted_by_a_later_commit(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.git("revert", "--no-edit", fix)
    _expect(repo, fix, ("absent", "file-back-to-before-fix"))


def test_fix_reverted_through_a_merge(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "topic")
    fix = repo.commit({_PATH: _FIXED})
    repo.git("checkout", "-q", "main")
    repo.commit({"README.md": "main moved\n"})
    repo.git("checkout", "-q", "topic")
    # The merge itself drops the fix: its tree takes main's version of the file.
    repo.git("merge", "-q", "--no-ff", "--no-commit", "main")
    repo.git("checkout", "main", "--", _PATH)
    repo.git("commit", "-q", "-m", "merge main")
    expect_equal(len(repo.git("rev-list", "--parents", "-n1", "HEAD").split()), 3)
    _expect(repo, fix, ("absent", "file-back-to-before-fix"))


def test_thread_path_deleted_at_the_head(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: None})
    _expect(repo, fix, ("absent", "thread-path-deleted"))


def test_an_emptied_file_is_not_called_deleted(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: ""})
    _expect(repo, fix, ("absent", "change-not-at-head"))


# 7897-A2: histories a line comparison would report as gone.


def test_moved_to_another_file(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _FILLER, "src/loader.py": _FIXED.removeprefix(_FILLER)})
    _expect(repo, fix, ("present", "moved-to-another-file"))


def test_renamed_file(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: None, "lib/app.py": _FIXED})
    _expect(repo, fix, ("present", "moved-to-another-file"))


def test_created_file_split_into_smaller_files(repo: Repo) -> None:
    parts = [f"{word} opens the {word} report for each {word} owner\n" for word in "abc"]
    fix = repo.commit({"doc.md": "".join(parts)})
    repo.commit({"doc.md": None, "a.md": parts[0], "b.md": parts[1], "c.md": parts[2]})
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")


def test_reworded_line(repo: Repo) -> None:
    before = "Run the tool before each release of the package.\n"
    fix = repo.commit({"doc.md": before})
    fix = repo.commit({"doc.md": "Run the signed tool twice before each public release.\n"})
    repo.commit({"doc.md": "Always run the signed tool twice before each public release!\n"})
    _expect(repo, fix, ("present", ""), "doc.md")


def test_removed_lines_stay_removed(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FILLER})
    repo.commit({_PATH: "import sys\n" + _FILLER})
    _expect(repo, fix, ("present", ""))


def test_deleted_file_stays_deleted(repo: Repo) -> None:
    fix = repo.commit({_PATH: None})
    repo.commit({"README.md": "new\n"})
    _expect(repo, fix, ("present", ""))


def test_removed_lines_that_return_are_absent(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FILLER})
    repo.commit({_PATH: "import sys\n" + _BUGGY})
    _expect(repo, fix, ("absent", "removed-lines-returned"))


def test_deleted_file_that_returns_is_absent(repo: Repo) -> None:
    fix = repo.commit({_PATH: None})
    repo.commit({_PATH: _BUGGY})
    _expect(repo, fix, ("absent", "file-back-to-before-fix"))


# The fix removed a block. Unrelated code that reuses its boilerplate lines came later.
@pytest.mark.parametrize(
    ("removed", "later"),
    [
        pytest.param(
            "try:\n    legacy_cleanup()\nexcept Exception:\n    pass\n",
            "def other():\n    try:\n        go()\n    except Exception:\n        pass\n",
            id="try",
        ),
        pytest.param("pass\n", "class E(Exception):\n    pass\n", id="one-line"),
        pytest.param(
            "  skip:\n    - merge\n", "other:\n  skip:\n    - merge\n  run: x\n", id="yaml"
        ),
    ],
)
def test_boilerplate_elsewhere_in_the_file_is_not_a_return(
    repo: Repo, removed: str, later: str
) -> None:
    start, end = "alpha = one(two)\n", "omega = three(four)\n"
    repo.commit({"x.txt": start + removed + end})
    fix = repo.commit({"x.txt": start + end})
    repo.commit({"x.txt": start + end + later})
    _expect(repo, fix, ("present", ""), "x.txt")


def test_a_removed_repeat_that_returns_is_absent(repo: Repo) -> None:
    repo.commit({"x.py": "go()\ngo()\n"})
    fix = repo.commit({"x.py": "go()\n"})
    repo.commit({"x.py": "go()\ngo()\nend()\n"})
    _expect(repo, fix, ("absent", "removed-lines-returned"), "x.py")


def test_a_line_replaced_by_a_repeat_is_not_a_removal(repo: Repo) -> None:
    repo.commit({"x.py": "def a():\n    x.close()\n\ndef b():\n    pass\n"})
    fixed = "def a():\n    x.close()\n\ndef b():\n    x.close()\n"
    fix = repo.commit({"x.py": fixed})
    repo.commit({"x.py": fixed + "\ndef c():\n    pass\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.py")


def test_a_repeated_line_with_a_changed_neighbor_is_unknown(repo: Repo) -> None:
    text = "def a():\n    guard()\n\ndef b():\n    {}pass\n"
    repo.commit({"x.py": text.format("")})
    fix = repo.commit({"x.py": text.format("guard()\n    ")})
    repo.commit({"x.py": text.format("guard()\n    ").replace("pass", "run()")})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.py")


# A file back to its exact pre-fix content is present only when the fix moved whole.


@pytest.mark.parametrize(
    ("before", "fixed"),
    [
        pytest.param("if a:\n    go()\nrun()\n", "if a:\n    go()\n    run()\n", id="indent"),
        pytest.param("check()\nsave()\n", "save()\ncheck()\n", id="reorder"),
        pytest.param(
            "def a():\n    guard()\n\ndef b():\n    pass\n",
            "def a():\n    guard()\n\ndef b():\n    guard()\n    pass\n",
            id="duplicate-line",
        ),
        pytest.param("a(t=30)\nb(t=10)\n", "a(t=30)\nb(t=30)\n", id="literal"),
    ],
)
def test_fix_without_new_distinct_text(repo: Repo, before: str, fixed: str) -> None:
    repo.commit({"x.py": before})
    fix = repo.commit({"x.py": fixed})
    _expect(repo, fix, ("present", ""), "x.py")
    repo.commit({"x.py": before})
    _expect(repo, fix, ("absent", "file-back-to-before-fix"), "x.py")


def test_fix_moved_out_with_the_file_restored(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _BUGGY, "src/loader.py": _FIXED.removeprefix(_FILLER)})
    _expect(repo, fix, ("present", "moved-to-another-file"))


@pytest.mark.parametrize(
    ("before", "fixed", "elsewhere"),
    [
        pytest.param(_BUGGY, _FIXED, "with open(name, mode) as handle:\n    pass\n", id="large"),
        pytest.param("check()\nsave()\n", "save()\ncheck()\n", "init()\ncheck()\n", id="reorder"),
        pytest.param(
            "guard()\ndef b():\n    pass\n",
            "guard()\ndef b():\n    guard()\n    pass\n",
            "def c():\n    run()\n    pass\n",
            id="duplicate-line",
        ),
        pytest.param(
            "r = get(url)\n",
            "r = get(url, timeout=30)\n",
            "q = post(url, timeout=30)\n",
            id="argument",
        ),
        pytest.param(
            "def f(x):\n    return x.y\n",
            "def f(x):\n    if x is None:\n        return None\n    return x.y\n",
            "def g(p):\n    if p is None:\n        return None\n    return p.z\n",
            id="guard",
        ),
    ],
)
def test_a_chance_match_elsewhere_is_not_a_move(
    repo: Repo, before: str, fixed: str, elsewhere: str
) -> None:
    repo.commit({"x.py": before})
    fix = repo.commit({"x.py": fixed})
    repo.commit({"x.py": before, "src/other.py": elsewhere})
    _expect(repo, fix, ("absent", "file-back-to-before-fix"), "x.py")


def test_one_matching_run_elsewhere_is_not_a_move(repo: Repo) -> None:
    repo.commit({"x.py": "r = get(url)\n"})
    fix = repo.commit({"x.py": "r = get(url, timeout=30)\n"})
    repo.commit({"x.py": "import sys\n", "src/other.py": "wait(timeout=seconds, url)\n"})
    _expect(repo, fix, ("absent", "change-not-at-head"), "x.py")


# Four of 25 new words are too few to stand in the file, and are not a move either.
def test_text_that_returns_to_the_thread_file_is_not_a_move(repo: Repo) -> None:
    words = [f"w{number}" for number in range(25)]
    repo.commit({"x.txt": "start\n"})
    fix = repo.commit({"x.txt": "start\n" + " ".join(words) + "\n"})
    repo.commit({"x.txt": "begin\n" + " ".join(words[:4]) + "\n"})
    _expect(repo, fix, ("absent", "change-not-at-head"), "x.txt")


# An unknown never claims that the fix is gone.


@pytest.mark.parametrize("path", [None, ""])
def test_thread_without_a_path(repo: Repo, path: str | None) -> None:
    _expect(repo, repo.commit({_PATH: _FIXED}), ("unknown", "no-thread-path"), path)


def test_commit_that_did_not_change_the_thread_path(repo: Repo) -> None:
    fix = repo.commit({"README.md": "fixed\n"})
    _expect(repo, fix, ("unknown", "path-not-changed-by-commit"))


def test_path_that_is_a_directory(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    _expect(repo, fix, ("unknown", "path-not-changed-by-commit"), "src")


def test_root_commit(repo: Repo) -> None:
    root = repo.git("rev-list", "--max-parents=0", "HEAD")
    _expect(repo, root, ("unknown", "root-commit"))


def test_merge_commit(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "topic")
    repo.commit({_PATH: _FIXED})
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "m", "topic")
    _expect(repo, repo.git("rev-parse", "HEAD"), ("unknown", "merge-commit"))


def test_binary_file(repo: Repo) -> None:
    repo.commit({"a.bin": b"\0one"})
    fix = repo.commit({"a.bin": b"\0two"})
    repo.commit({"a.bin": b"\0one"})
    _expect(repo, fix, ("unknown", "binary-file"), "a.bin")


def test_change_with_no_new_token_runs(repo: Repo) -> None:
    repo.commit({"list.txt": "a b\nb a\na b a\n"})
    fix = repo.commit({"list.txt": "a b\nb a\nb a b\n"})
    repo.commit({"list.txt": "a b\nb a\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "list.txt")


def test_reorder_only_fix_in_a_file_that_changed_again(repo: Repo) -> None:
    repo.commit({"x.py": "check(one)\nsave(two)\n"})
    fix = repo.commit({"x.py": "save(two)\ncheck(one)\n"})
    repo.commit({"x.py": "check(one)\nsave(two)\nlast()\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.py")


def test_indentation_only_fix_in_a_file_that_changed_again(repo: Repo) -> None:
    repo.commit({"x.py": "if a:\n    go()\nrun()\n"})
    fix = repo.commit({"x.py": "if a:\n    go()\n    run()\n"})
    repo.commit({"x.py": "if a:\n    go()\nrun()\nlast()\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.py")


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
    outputs: list[str] = []
    run_git = fix_presence.run_git

    def recording_git(path: str, *args: str, **options: Any) -> tuple[int, str, str]:
        result = run_git(path, *args, **options)
        outputs.append(result[1] if args[0] == "diff" else "")
        return result

    monkeypatch.setattr(fix_presence, "run_git", recording_git)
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

    def slow_git(path: str, *args: str, **options: Any) -> tuple[int, str, str]:
        limits.append(options["timeout"])
        now[0] += 10
        return run_git(path, *args, **options)

    monkeypatch.setattr(fix_presence, "run_git", slow_git)
    monkeypatch.setattr(fix_presence, "time", SimpleNamespace(monotonic=lambda: now[0]))
    _expect(repo, fix, ("unknown", "time-budget-spent"))
    expect_equal(limits, [30, 20, 10])


def test_a_git_timeout_reports_the_budget(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    fix = repo.commit({_PATH: _FIXED})
    now = [0.0]

    def stuck_git(_path: str, *_args: str, **options: Any) -> tuple[int, str, str]:
        now[0] += options["timeout"]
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

    def counting_git(path: str, *args: str, **options: Any) -> tuple[int, str, str]:
        if "-U0" in args:
            batches.append(sum(arg.startswith(":(top,literal)") for arg in args))
        return run_git(path, *args, **options)

    monkeypatch.setattr(fix_presence, "run_git", counting_git)
    monkeypatch.setattr(fix_presence, "_FILES_PER_DIFF", 2)
    _expect(repo, fix, ("present", "moved-to-another-file"), "doc.md")
    expect_equal(batches, [2, 2, 1])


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
    outputs: list[str] = []
    run_git = fix_presence.run_git

    def recording_git(path: str, *args: str, **options: Any) -> tuple[int, str, str]:
        result = run_git(path, *args, **options)
        outputs.append(result[1] if args[0] == "diff" else "")
        return result

    monkeypatch.setattr(fix_presence, "run_git", recording_git)
    _expect(repo, fix, ("absent", "thread-path-deleted"), "doc.md")
    expect("one small file" in outputs[-1], "the small file was not read")
    expect("filler" not in outputs[-1], "the big file was read")


def test_a_partial_clone_fetches_nothing(repo: Repo, tmp_path: Path) -> None:
    fix = repo.commit({_PATH: _FIXED})
    repo.commit({_PATH: _BUGGY})
    repo.git("config", "uploadpack.allowFilter", "true")
    clone = tmp_path / "partial"
    repo.git("clone", "-q", "--filter=blob:none", repo.root.as_uri(), str(clone))
    packs = sorted(clone.glob(".git/objects/pack/*"))
    check = fix_presence.presence_checker(repo.head, str(clone))
    expect_equal(check(fix, _PATH), ("unknown", "blob-not-in-clone"))
    expect_equal(sorted(clone.glob(".git/objects/pack/*")), packs)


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


def test_git_failure_reports_the_reason(repo: Repo) -> None:
    verdict, detail = _check(repo, "f" * 40)
    expect_equal((verdict, detail.partition(": ")[0]), ("unknown", "git-error"))


@pytest.mark.parametrize("path", ["src/[ab].py", ":(top)a.py", ":!a.py"])
def test_a_path_with_pathspec_characters_is_literal(repo: Repo, path: str) -> None:
    fix = repo.commit({path: _FIXED, "src/a.py": "x = 1\n"})
    repo.commit({path: None})
    _expect(repo, fix, ("absent", "thread-path-deleted"), path)


def test_an_added_line_that_looks_like_a_diff_header_still_counts(repo: Repo) -> None:
    text = "++ b/alpha beta gamma\n++ b/delta epsilon zeta\n"
    fix = repo.commit({"notes.txt": text})
    repo.commit({"notes.txt": None, "kept.txt": text})
    _expect(repo, fix, ("present", "moved-to-another-file"), "notes.txt")
