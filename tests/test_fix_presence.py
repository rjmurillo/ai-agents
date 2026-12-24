"""Tests for presence_checker on real repositories (issue #7897).

The comments name the acceptance criteria of the issue as 7897-A1 to 7897-A4.
The limits and the calls to git are tested in test_fix_presence_limits.py, and the
status that the two readers report in test_fix_presence_reports.py.
"""

from __future__ import annotations

import pytest

from tests.fix_presence_support import BUGGY as _BUGGY
from tests.fix_presence_support import FILLER as _FILLER
from tests.fix_presence_support import FIXED as _FIXED
from tests.fix_presence_support import PATH as _PATH
from tests.fix_presence_support import Repo, make_repo
from tests.fix_presence_support import check_fix as _check
from tests.fix_presence_support import expect_fix as _expect
from tests.lib.expectations import expect_equal

repo = pytest.fixture(make_repo, name="repo")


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


# None of these fixes has text that tells the fixed file from the file before it.
_NO_NEW_TEXT = [
    pytest.param(
        "get(a, timeout=30)\nput(b, timeout=10)\n",
        "get(a, timeout=30)\nput(b, timeout=30)\n",
        id="reused-text",
    ),
    pytest.param(
        "if a:\n    return\none()\ntwo()\n",
        "if a:\n    return\none()\nif a:\n    return\ntwo()\n",
        id="repeated-lines",
    ),
    pytest.param("check(one)\nsave(two)\n", "save(two)\ncheck(one)\n", id="moved-line"),
    pytest.param("if a:\n    go()\nrun()\n", "if a:\n    go()\n    run()\n", id="indented-line"),
    pytest.param("a\n", "  a\n", id="one-indented-word"),
]


@pytest.mark.parametrize(("before", "fixed"), _NO_NEW_TEXT)
def test_path_of_a_fix_without_new_text_deleted(repo: Repo, before: str, fixed: str) -> None:
    repo.commit({"x.py": before})
    fix = repo.commit({"x.py": fixed})
    repo.commit({"x.py": None, "other.py": "unrelated = 1\n"})
    _expect(repo, fix, ("absent", "thread-path-deleted"), "x.py")


@pytest.mark.parametrize(("before", "fixed"), _NO_NEW_TEXT)
def test_path_of_a_fix_without_new_text_renamed(repo: Repo, before: str, fixed: str) -> None:
    repo.commit({"x.py": before})
    fix = repo.commit({"x.py": fixed})
    repo.commit({"x.py": None, "y.py": fixed + "last()\n"})
    _expect(repo, fix, ("present", "moved-to-another-file"), "x.py")


# The removed text is still gone, so this fix stands.
def test_path_of_a_removal_only_fix_deleted(repo: Repo) -> None:
    repo.commit({"x.py": "keep = 1\ndebug()\n"})
    fix = repo.commit({"x.py": "keep = 1\n"})
    repo.commit({"x.py": None})
    _expect(repo, fix, ("present", ""), "x.py")


# The line of the fix is unchanged in the renamed file, but the line below it is not.
def test_a_small_fix_renamed_with_an_edit_next_to_it(repo: Repo) -> None:
    repo.commit({"x": "timeout: 10\nretries: 3\n"})
    fix = repo.commit({"x": "timeout: 30\nretries: 3\n"})
    repo.commit({"x": None, "y": "timeout: 30\ndebug: no\n"})
    _expect(repo, fix, ("present", "moved-to-another-file"), "x")


def test_a_common_line_in_another_file_does_not_hide_a_revert(repo: Repo) -> None:
    before = "def load():\n    work()\n\ndef other():\n    work()\n"
    repo.commit({"a.py": before})
    fix = repo.commit({"a.py": before.replace("work()\n\n", "work()\n    return None\n\n")})
    repo.commit({"a.py": "import os\n" + before, "b.py": "if x:\n    return None\n"})
    _expect(repo, fix, ("absent", "change-not-at-head"), "a.py")


def test_a_removal_too_small_to_compare(repo: Repo) -> None:
    repo.commit({"x.txt": "x\ny\n"})
    fix = repo.commit({"x.txt": "x\n"})
    repo.commit({"x.txt": "x\nz\n"})
    _expect(repo, fix, ("unknown", "no-new-text-to-compare"), "x.txt")


# "level = 2" at the end of a file brings one new triple. The share needs two, so only a
# file that holds the whole line counts.
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("level = 2\n", ("present", "moved-to-another-file")),
        ("level = 3\n", ("absent", "thread-path-deleted")),
    ],
)
def test_a_fix_of_one_triple_in_a_renamed_file(
    repo: Repo, line: str, expected: tuple[str, str]
) -> None:
    repo.commit({"x.ini": "level = 1\n"})
    fix = repo.commit({"x.ini": "level = 2\n"})
    repo.commit({"x.ini": None, "y.ini": "name = b\n" + line})
    _expect(repo, fix, expected, "x.ini")


def test_a_fix_of_one_triple_moved_out_of_an_emptied_file(repo: Repo) -> None:
    repo.commit({"x.ini": "level = 1\n"})
    fix = repo.commit({"x.ini": "level = 2\n"})
    repo.commit({"x.ini": "", "y.ini": "level = 2\n"})
    _expect(repo, fix, ("present", "moved-to-another-file"), "x.ini")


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
    repo.commit({"doc.md": before})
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


# The kept share is 15% of the new pairs: 5 of 25 stand, 3 of 25 do not.
@pytest.mark.parametrize(("kept", "verdict"), [(6, "present"), (4, "absent")])
def test_the_share_of_the_text_that_must_stand(repo: Repo, kept: int, verdict: str) -> None:
    words = [f"w{number}" for number in range(25)]
    repo.commit({"x.txt": "start\n"})
    fix = repo.commit({"x.txt": "start\n" + " ".join(words) + "\n"})
    repo.commit({"x.txt": "begin\n" + " ".join(words[:kept]) + "\n"})
    expect_equal(_check(repo, fix, "x.txt")[0], verdict)


# The share for a move is 8% of the new triples: 4 of 49 are enough, 3 are not.
@pytest.mark.parametrize(("moved", "verdict"), [(6, "present"), (5, "absent")])
def test_the_share_of_the_text_that_must_move(repo: Repo, moved: int, verdict: str) -> None:
    words = [f"w{number}" for number in range(50)]
    repo.commit({"x.txt": "start\n"})
    fix = repo.commit({"x.txt": "start\n" + " ".join(words) + "\n"})
    repo.commit({"x.txt": "begin\n", "y.txt": " ".join(words[:moved]) + "\n"})
    expect_equal(_check(repo, fix, "x.txt")[0], verdict)


# Of 20 removed words, the runs of four that are back decide: half of them is enough.
@pytest.mark.parametrize(("back", "verdict"), [(14, "absent"), (8, "present")])
def test_the_share_of_removed_text_that_must_return(repo: Repo, back: int, verdict: str) -> None:
    words = [f"w{number}" for number in range(20)]
    repo.commit({"x.txt": "start\n" + " ".join(words) + "\n"})
    fix = repo.commit({"x.txt": "start\n"})
    repo.commit({"x.txt": "start\n" + " ".join(words[:back]) + "\n"})
    expect_equal(_check(repo, fix, "x.txt")[0], verdict)


# The neighbors of the removed lines stand elsewhere, which is not a move of the fix.
def test_returned_lines_are_not_a_move(repo: Repo) -> None:
    first, last = "alpha = one(two)\n", "omega = three(four)\n"
    before = first + "legacy = True\nstale = False\n" + last
    repo.commit({"x.py": before})
    fix = repo.commit({"x.py": first + last})
    repo.commit({"x.py": before + "z()\n", "y.py": first + last})
    _expect(repo, fix, ("absent", "removed-lines-returned"), "x.py")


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
