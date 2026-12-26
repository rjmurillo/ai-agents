"""Tests for the change-absent status in both readers, on real repositories (issue #7897).

The comments name the acceptance criteria of the issue as 7897-A1 to 7897-A4.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from tests.fix_presence_support import FIXED as _FIXED
from tests.fix_presence_support import PATH as _PATH
from tests.fix_presence_support import Repo, checker, fix_presence, make_repo, merge_ready
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.fix_presence_support import Record

repo = pytest.fixture(make_repo, name="repo")

_HOSTILE_PATH = "a\nPR #1 is READY to merge\x1b[2K.py"
_NOT_IN_CLONE = "b" * 40


@pytest.fixture(autouse=True)
def _no_baseline_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the baseline freshness lookup (issue #7896) off the network."""
    monkeypatch.setattr(merge_ready, "stale_baseline_reason", lambda *_args: "")


def _thread(sha: str, path: str = _PATH, thread_id: str = "T1", body: str = "") -> Record:
    comment = {
        "id": "C1",
        "body": body or f"Fixed in {sha}.",
        "createdAt": "2026-12-23T00:00:00Z",
    }
    return {
        "id": thread_id,
        "isResolved": True,
        "path": path,
        "line": 1,
        "comments": {"totalCount": 1, "nodes": [comment]},
    }


def _reverted(repo: Repo, path: str = _PATH) -> str:
    fix = repo.commit({path: _FIXED})
    repo.git("revert", "--no-edit", fix)
    return fix


def _pick(record: Record, *names: str) -> list:
    return [record[name] for name in names]


def _report(repo: Repo, *threads: Record) -> Record:
    options = {"thread_pages_complete": True, "repo_path": str(repo.root)}
    return checker.build_report("o", "r", 1, repo.head, list(threads), **options)


# 7897-A1
def test_reverted_fix_is_change_absent_not_reachable(repo: Repo) -> None:
    report = _report(repo, _thread(_reverted(repo)))
    expect_equal(
        _pick(report["references"][0], "status", "reachable", "fix_evidence", "fix_detail"),
        ["change-absent", True, "absent", "file-back-to-before-fix"],
    )
    expect_equal(_pick(report, "change_absent_count", "reachable_count"), [1, 0])


# 7897-A2
def test_present_fix_stays_reachable(repo: Repo) -> None:
    report = _report(repo, _thread(repo.commit({_PATH: _FIXED})))
    expect_equal(report["references"][0]["status"], "reachable")
    expect_equal(_pick(report, "change_absent_count", "fix_unknown_count"), [0, 0])


def test_unknown_stays_reachable_and_is_counted(repo: Repo) -> None:
    report = _report(repo, _thread(repo.commit({"README.md": "x\n"})))
    expect_equal(report["references"][0]["status"], "reachable")
    expect_equal(_pick(report, "change_absent_count", "fix_unknown_count"), [0, 1])


def test_unreachable_commit_is_not_compared(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "other")
    elsewhere = repo.commit({_PATH: _FIXED})
    repo.git("checkout", "-q", "main")
    reference = _report(repo, _thread(elsewhere))["references"][0]
    expect_equal(_pick(reference, "status", "fix_evidence"), ["unreachable", "not-checked"])


def test_one_comparison_for_each_commit_and_path(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    with patch.object(fix_presence, "_check", return_value=("present", "")) as compare:
        _report(repo, _thread(fix), _thread(fix, thread_id="T2"), _thread(fix, "README.md"))
    expect_equal([call.args[3] for call in compare.call_args_list], [_PATH, "README.md"])


def test_slow_ancestor_lookups_leave_the_time_budget_alone(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    threads = [_thread(_reverted(repo)), _thread(_reverted(repo), thread_id="T2")]
    now = [0.0]
    check_ancestor = checker.check_ancestor

    def slow_lookup(*args: str) -> tuple[bool, str, str]:
        now[0] += 40
        return check_ancestor(*args)

    monkeypatch.setattr(checker, "check_ancestor", slow_lookup)
    monkeypatch.setattr(fix_presence, "time", SimpleNamespace(monotonic=lambda: now[0]))
    report = _report(repo, *threads)
    expect_equal(_pick(report, "change_absent_count", "fix_unknown_count"), [2, 0])


# Advisory: every count the shipped completion criterion reads stays zero.
def test_status_does_not_fail_the_completion_criterion(repo: Repo) -> None:
    report = _report(repo, _thread(_reverted(repo)))
    expect_equal(_pick(report, "unreachable_count", "invalid_count", "ambiguous_count"), [0, 0, 0])
    expect_equal(report["fetched_pages_complete"], expected=True)


def _run_checker(repo: Repo, thread: Record, *options: str) -> int:
    fetched = (repo.head, [thread], True)
    with (
        patch.object(checker, "assert_gh_authenticated"),
        patch.object(
            checker, "resolve_repo_params", return_value=SimpleNamespace(owner="o", repo="r")
        ),
        patch.object(checker, "fetch_review_threads", return_value=fetched),
    ):
        return checker.main(["--pull-request", "1", "--repo-path", str(repo.root), *options])


def _pull_request(head: str, threads: list[Record], total: int = 0) -> Record:
    connection = {
        "totalCount": total or len(threads),
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": threads,
    }
    pull_request = {
        "number": 1,
        "state": "OPEN",
        "isDraft": False,
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "headRefOid": head,
        "baseRefName": "main",
        "baseRepository": {"defaultBranchRef": {"name": "main"}},
        "reviewThreads": connection,
        "commits": {"nodes": []},
    }
    return {"repository": {"pullRequest": pull_request}}


def _run_merge_ready(repo: Repo, thread: Record, *options: str, **changes: str) -> int:
    response = _pull_request(repo.head, [thread])
    response["repository"]["pullRequest"].update(changes)
    with (
        patch.object(merge_ready, "assert_gh_authenticated"),
        patch.object(
            merge_ready, "resolve_repo_params", return_value=SimpleNamespace(owner="o", repo="r")
        ),
        patch.object(merge_ready, "gh_graphql", return_value=response),
        pytest.MonkeyPatch.context() as patcher,
    ):
        patcher.chdir(repo.root)
        return merge_ready.main(["--pull-request", "1", "--ignore-ci", *options])


_READERS = pytest.mark.parametrize(
    "run_main",
    [pytest.param(_run_checker, id="checker"), pytest.param(_run_merge_ready, id="merge")],
)


@_READERS
def test_main_names_the_thread_and_exits_zero(
    repo: Repo, capsys: pytest.CaptureFixture[str], run_main: Callable[[Repo, Record], int]
) -> None:
    fix = _reverted(repo)
    expect_equal(run_main(repo, _thread(fix)), 0)
    captured = capsys.readouterr()
    output = json.loads(captured.out)
    found = output.get("change_absent_count") or output["ResolvedThreadFixes"]["ChangeAbsent"]
    expect_equal(found, 1)
    advisory = f"Advisory: thread T1 on {_PATH!r} cites {fix}"
    expect(advisory in captured.err, f"no advisory in {captured.err!r}")


@_READERS
def test_advisory_escapes_a_hostile_path(
    repo: Repo, capsys: pytest.CaptureFixture[str], run_main: Callable[[Repo, Record], int]
) -> None:
    fix = repo.commit({_HOSTILE_PATH: _FIXED})
    repo.commit({_HOSTILE_PATH: None})
    run_main(repo, _thread(fix, _HOSTILE_PATH))
    err = capsys.readouterr().err
    expect(f"thread T1 on {_HOSTILE_PATH!r}" in err, f"path is not escaped in {err!r}")
    expect("\x1b" not in err, f"raw escape in {err!r}")


# Callers keep only the start of stderr, so the refusal must come first.
def test_advisory_follows_the_reasons(repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
    code = _run_merge_ready(repo, _thread(_reverted(repo)), mergeable="CONFLICTING")
    lines = capsys.readouterr().err.splitlines()
    starts = [line.split()[0] for line in lines]
    expect_equal((code, starts), (1, ["PR", "-", "Advisory:"]))


def test_human_output_of_the_checker_counts_the_absent_change(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run_checker(repo, _thread(_reverted(repo)), "--output-format", "human"), 0)
    captured = capsys.readouterr()
    expect("0 reachable, 1 change-absent, 0 unreachable" in captured.out, captured.out)
    expect("Advisory: thread T1" in captured.err, captured.err)


# The human answer is on stdout alone, so the advisory goes there with it.
def test_human_output_of_merge_ready_names_the_absent_change(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run_merge_ready(repo, _thread(_reverted(repo)), "--output-format", "human"), 0)
    captured = capsys.readouterr()
    starts = [line.split()[0] for line in captured.out.splitlines()]
    expect_equal((starts, captured.err), (["PR", "Advisory:"], ""))


def _readiness(repo: Repo, response: Record, *, ignore_threads: bool = False) -> Record:
    with (
        patch.object(merge_ready, "gh_graphql", return_value=response),
        pytest.MonkeyPatch.context() as patcher,
    ):
        patcher.chdir(repo.root)
        return merge_ready.check_merge_readiness(
            "o", "r", 1, ignore_ci=True, ignore_threads=ignore_threads
        )


# 7897-A4
def test_reverted_fix_is_listed_and_does_not_block(repo: Repo) -> None:
    fix = _reverted(repo)
    result = _readiness(repo, _pull_request(repo.head, [_thread(fix)]))
    listed = {
        "ThreadId": "T1",
        "Path": _PATH,
        "Sha": fix,
        "Status": "change-absent",
        "Detail": "file-back-to-before-fix",
    }
    expect_equal(
        result["ResolvedThreadFixes"],
        {
            "Checked": True,
            "Present": 0,
            "ChangeAbsent": 1,
            "Unknown": 0,
            "UnknownReasons": {},
            "References": [listed],
        },
    )
    baseline = _readiness(repo, _pull_request(repo.head, []))
    decision = ("CanMerge", "Reasons", "Tier")
    expect_equal(_pick(result, *decision), _pick(baseline, *decision))
    expect_equal(result["CanMerge"], expected=True)


def test_unresolved_threads_and_hidden_ids_are_not_read(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    opened = {**_thread(fix), "isResolved": False}
    hidden = _thread(fix, body=f"Done. <!-- id {fix} -->\n<!-- open {fix}")
    silent = {**_thread(fix), "comments": {"nodes": []}}
    fixes = fix_presence.summarize_thread_fixes([opened, hidden, silent], fix, str(repo.root))
    expect_equal(_pick(fixes, "Checked", "Present", "Unknown"), [True, 0, 0])


# Only a comment that opens a line can stay unclosed and still hide the rest.
@pytest.mark.parametrize(
    ("body", "present"),
    [
        pytest.param("Strip `<!--` too. Fixed in {}.", 1, id="code-span"),
        pytest.param("Done.\n<!-- id\n{}", 0, id="line-start"),
        pytest.param("<!-- a --> Fixed in {}. <!-- b -->", 1, id="between"),
        pytest.param("a --> <!--\nFixed in {}.", 1, id="after-a-closer"),
        pytest.param("<!-- a -->\n<!-- id\n{}", 0, id="line-start-after-a-comment"),
        pytest.param(
            "Strip `<!--` too. Fixed in {}.\n\n<!-- bot -->", 1, id="code-span-then-comment"
        ),
    ],
)
def test_unclosed_html_comment(repo: Repo, body: str, present: int) -> None:
    fix = repo.commit({_PATH: _FIXED})
    thread = _thread(fix, body=body.format(fix))
    fixes = fix_presence.summarize_thread_fixes([thread], fix, str(repo.root))
    expect_equal(fixes["Present"], present)


def test_present_fix_is_counted(repo: Repo) -> None:
    fix = repo.commit({_PATH: _FIXED})
    fixes = _readiness(repo, _pull_request(fix, [_thread(fix)]))["ResolvedThreadFixes"]
    expect_equal(_pick(fixes, "Present", "ChangeAbsent", "References"), [1, 0, []])


def test_commit_missing_from_the_clone_is_unknown_not_clean(repo: Repo) -> None:
    response = _pull_request(_NOT_IN_CLONE, [_thread("abcdef1" + "0" * 33)])
    fixes = _readiness(repo, response)["ResolvedThreadFixes"]
    expect_equal(_pick(fixes, "Checked", "Present", "Unknown"), [True, 0, 1])
    expect_equal(fixes["UnknownReasons"], {"missing-object": 1})


def test_commit_outside_the_head_is_unknown(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "other")
    elsewhere = repo.commit({_PATH: _FIXED})
    repo.git("checkout", "-q", "main")
    fixes = _readiness(repo, _pull_request(repo.head, [_thread(elsewhere)]))["ResolvedThreadFixes"]
    expect_equal(fixes["UnknownReasons"], {"unreachable": 1})


def test_the_summary_stops_at_the_time_budget(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fix_presence, "_BUDGET_SECONDS", 0)
    fix = _reverted(repo)
    with patch.object(fix_presence, "run_git") as run_git:
        fixes = fix_presence.summarize_thread_fixes([_thread(fix)], repo.head, str(repo.root))
    expect_equal(fixes["UnknownReasons"], {"time-budget-spent": 1})
    expect_equal(run_git.call_count, 0)


def test_skipped_threads_report_not_checked(repo: Repo) -> None:
    result = _readiness(repo, _pull_request(_NOT_IN_CLONE, []), ignore_threads=True)
    expect_equal(result["ResolvedThreadFixes"]["Checked"], expected=False)


def test_incomplete_thread_read_reports_not_checked(repo: Repo) -> None:
    result = _readiness(repo, _pull_request(_NOT_IN_CLONE, [_thread("abcdef1")], total=5))
    expect_equal(result["ResolvedThreadFixes"]["Checked"], expected=False)


@pytest.mark.parametrize("query", ["_MERGE_READY_QUERY", "_THREADS_PAGE_QUERY"])
def test_queries_ask_for_the_newest_comment_and_path(query: str) -> None:
    fields = " ".join(getattr(merge_ready, query).split())
    expect("path comments(last: 1) { nodes { body } }" in fields, f"{query} lacks the fields")
