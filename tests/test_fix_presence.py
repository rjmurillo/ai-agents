"""Tests for check_fix_present on real repositories (issue #7897).

The comments name the acceptance criteria of the issue as 7897-A1 to 7897-A4.
The status that the two readers report is tested in test_fix_presence_reports.py.
"""

from __future__ import annotations

import pytest

from tests.fix_presence_support import BUGGY as _BUGGY
from tests.fix_presence_support import FILLER as _FILLER
from tests.fix_presence_support import FIXED as _FIXED
from tests.fix_presence_support import PATH as _PATH
from tests.fix_presence_support import Repo, commit_ancestry, make_repo
from tests.lib.expectations import expect_equal

repo = pytest.fixture(make_repo, name="repo")


def _expect(repo: Repo, sha: str, verdict: tuple[str, str], path: str | None = _PATH) -> None:
    found = commit_ancestry.check_fix_present(sha, repo.head, path, str(repo.root))
    expect_equal(found, verdict)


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


def test_indentation_only_fix_in_a_file_that_changed_again(repo: Repo) -> None:
    repo.commit({"x.py": "if a:\n    go()\nrun()\n"})
    fix = repo.commit({"x.py": "if a:\n    go()\n    run()\n"})
    repo.commit({"x.py": "if a:\n    go()\nrun()\nlast()\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.py")


def test_git_failure_reports_the_reason(repo: Repo) -> None:
    verdict, detail = commit_ancestry.check_fix_present("f" * 40, repo.head, _PATH, str(repo.root))
    expect_equal((verdict, detail.partition(": ")[0]), ("unknown", "git-error"))


def test_a_path_with_glob_characters_is_literal(repo: Repo) -> None:
    fix = repo.commit({"src/[ab].py": _FIXED, "src/a.py": "x = 1\n"})
    repo.commit({"src/[ab].py": None})
    _expect(repo, fix, ("absent", "thread-path-deleted"), "src/[ab].py")


def test_an_added_line_that_looks_like_a_diff_header_still_counts(repo: Repo) -> None:
    text = "++ b/alpha beta gamma\n++ b/delta epsilon zeta\n"
    fix = repo.commit({"notes.txt": text})
    repo.commit({"notes.txt": None, "kept.txt": text})
    _expect(repo, fix, ("present", "moved-to-another-file"), "notes.txt")
