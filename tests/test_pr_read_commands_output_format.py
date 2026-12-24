"""--output-format behavior of the PR commands that print a flat JSON object (issue #7855).

``json`` and a redirected ``auto`` print only the object on stdout. ``human``
prints a summary and no JSON. The exit code is the same in every format.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.github_core.api import RepoInfo
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

    # Runs a command's main with the case's own arguments, then the ones passed in.
    _Runner = Callable[..., int]


def _load(name: str) -> ModuleType:
    # A private key, so this file never replaces a module other tests patch by name.
    return import_skill_script(
        f".claude/skills/github/scripts/pr/{name}.py", f"{name}_output_format"
    )


def _stub_repo(monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> None:
    monkeypatch.setattr(module, "assert_gh_authenticated", lambda: None)
    monkeypatch.setattr(
        module, "resolve_repo_params", lambda *_: RepoInfo(owner="o", repo="r"), raising=False
    )


def _merge_ready(monkeypatch: pytest.MonkeyPatch, *reasons: str) -> _Runner:
    mod = _load("test_pr_merge_ready")
    _stub_repo(monkeypatch, mod)
    readiness = {
        "CanMerge": not reasons,
        "Reasons": list(reasons),
        "ResolvedThreadFixes": {"References": []},
    }
    monkeypatch.setattr(mod, "check_merge_readiness", lambda *_, **__: readiness)
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _thread(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("get_thread_by_id")
    _stub_repo(monkeypatch, mod)
    node = {
        "id": "PRRT_x",
        "isResolved": False,
        "path": "a.py",
        "line": 3,
        "comments": {"totalCount": 1, "nodes": [{"databaseId": 1, "body": "hi"}]},
    }
    monkeypatch.setattr(mod, "gh_graphql", lambda *_: {"node": node})
    return lambda *argv: mod.main(["--thread-id", "PRRT_x", *argv])


def _history(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("get_thread_conversation_history")
    _stub_repo(monkeypatch, mod)
    info = {"ThreadId": "PRRT_x", "IsResolved": True, "Path": "a.py", "TotalComments": 1}
    comments = [{"databaseId": 1, "body": "looks good", "author": {"login": "octocat"}}]
    monkeypatch.setattr(mod, "fetch_thread_comments", lambda _: (info, comments))
    return lambda *argv: mod.main(["--thread-id", "PRRT_x", *argv])


def _reviewers(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("get_pr_reviewers")
    _stub_repo(monkeypatch, mod)
    monkeypatch.setattr(
        mod, "_fetch_author_and_review_requests", lambda *_: ({"login": "author"}, [])
    )
    monkeypatch.setattr(mod, "_fetch_review_authors", lambda *_: [])
    monkeypatch.setattr(mod, "_fetch_legacy_author", lambda *_: "author")
    comment = {"user": {"login": "octocat", "type": "User", "id": 5}}
    monkeypatch.setattr(
        mod, "_fetch_complete_comments", lambda url: [comment] if "/pulls/" in url else []
    )
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _by_reviewer(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("get_pr_comments_by_reviewer")
    _stub_repo(monkeypatch, mod)
    result = {
        "total_comments": 2,
        "total_reviewers": 1,
        "prs_processed": 1,
        "reviewers": [{"login": "octocat", "total_comments": 2}],
    }
    monkeypatch.setattr(mod, "get_pr_comments_by_reviewer", lambda *_, **__: result)
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _followups(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("detect_copilot_followup_pr")
    _stub_repo(monkeypatch, mod)
    analysis = {
        "followUpPRNumber": 8,
        "category": "DUPLICATE",
        "recommendation": "CLOSE_AS_DUPLICATE",
    }
    result = {
        "followUpPRs": [{"number": 8}],
        "analysis": [analysis],
        "recommendation": "CLOSE_AS_DUPLICATE",
    }
    monkeypatch.setattr(mod, "detect_followups", lambda *_: result)
    return lambda *argv: mod.main(["--pr-number", "7", *argv])


def _stale(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("detect_stale_pr_comments")
    _stub_repo(monkeypatch, mod)
    monkeypatch.setattr(mod, "fetch_review_threads", lambda *_: [{"id": "T1", "path": "gone.py"}])
    monkeypatch.setattr(mod, "fetch_pr_files", lambda *_: {"kept.py"})
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _shas(monkeypatch: pytest.MonkeyPatch, *, pages_complete: bool = True) -> _Runner:
    mod = _load("check_review_thread_resolution_shas")
    _stub_repo(monkeypatch, mod)
    monkeypatch.setattr(mod, "fetch_review_threads", lambda *_: ("a" * 40, [], pages_complete))
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _suppressed(monkeypatch: pytest.MonkeyPatch) -> _Runner:
    mod = _load("check_suppressed_review_findings")
    _stub_repo(monkeypatch, mod)
    review = {
        "id": 1,
        "user": {"login": "copilot-pull-request-reviewer[bot]"},
        "commit_id": "abc",
        "body": "<summary>Suppressed comments (1)</summary>\n\n**a.py:3**\n* text\n</details>",
    }
    monkeypatch.setattr(mod, "fetch_reviews", lambda *_: [review])
    monkeypatch.setattr(mod, "fetch_pr_head", lambda *_: "abc")
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


def _close(monkeypatch: pytest.MonkeyPatch, state: str = "OPEN") -> _Runner:
    mod = _load("close_pr")
    _stub_repo(monkeypatch, mod)
    monkeypatch.setattr(mod, "pr_state", lambda *_: state)
    monkeypatch.setattr(mod, "close_pull_request", lambda *_: None)
    return lambda *argv: mod.main(["--pull-request", "7", *argv])


_THREADS = [{"id": "PRRT_a"}, {"id": "PRRT_b"}]


def _unresolve(monkeypatch: pytest.MonkeyPatch, threads: list[dict[str, str]]) -> _Runner:
    mod = _load("unresolve_pr_review_thread")
    _stub_repo(monkeypatch, mod)
    monkeypatch.setattr(mod, "get_resolved_threads", lambda _: threads)

    def graphql(query, variables):
        if "unresolveReviewThread(" in query:
            return {"unresolveReviewThread": {"thread": {"id": "x", "isResolved": False}}}
        return {"node": {"id": variables["threadId"], "isResolved": True}}

    monkeypatch.setattr(mod, "gh_graphql", graphql)
    return mod.main


def _unresolve_one(monkeypatch: pytest.MonkeyPatch, *extra: str) -> _Runner:
    main = _unresolve(monkeypatch, _THREADS)
    return lambda *argv: main(["--thread-id", "PRRT_a", *extra, *argv])


def _unresolve_all(
    monkeypatch: pytest.MonkeyPatch, *extra: str, threads: list[dict[str, str]] = _THREADS
) -> _Runner:
    main = _unresolve(monkeypatch, threads)
    return lambda *argv: main(["--pull-request", "7", "--all", *extra, *argv])


def _reply(monkeypatch: pytest.MonkeyPatch, *extra: str, duplicate: bool = False) -> _Runner:
    mod = _load("post_pr_comment_reply")
    _stub_repo(monkeypatch, mod)
    url = "https://github.com/o/r/pull/7#c1"
    existing = {"id": 1, "html_url": url} if duplicate else None
    monkeypatch.setattr(mod, "_check_target_exists", lambda *_: None)
    monkeypatch.setattr(mod, "_find_duplicate", lambda *_: existing)

    class _Posted:
        returncode, stderr, stdout = 0, "", json.dumps({"id": 1, "html_url": url})

    monkeypatch.setattr(mod.subprocess, "run", lambda *_, **__: _Posted())
    return lambda *argv: mod.main(["--pull-request", "7", "--body", "thanks", *extra, *argv])


# name -> (runner factory, exit code, a JSON key, text the human output contains)
_CASES: dict[str, tuple[Callable[..., _Runner], int, str, str]] = {
    "ready": (_merge_ready, 0, "CanMerge", "PR #7 is READY to merge"),
    "not-ready": (
        lambda m: _merge_ready(m, "1 unresolved thread"),
        1,
        "CanMerge",
        "  - 1 unresolved thread",
    ),
    "thread": (_thread, 0, "thread_id", "Thread PRRT_x on a.py:3: unresolved, 1 comment(s)"),
    "history": (_history, 0, "ThreadId", "@octocat: looks good"),
    "reviewers": (_reviewers, 0, "total_reviewers", "1 human and 0 bot reviewer(s): octocat(1)"),
    "by-reviewer": (_by_reviewer, 0, "reviewers", "  octocat: 2"),
    "followups": (_followups, 0, "recommendation", "  #8: DUPLICATE, CLOSE_AS_DUPLICATE"),
    "stale": (_stale, 0, "StaleComments", "PR #7: 1 stale, 0 outdated, 0 active"),
    "shas": (_shas, 0, "sha_reference_count", "0 commit reference(s) in 0 resolved thread(s)"),
    "shas-partial": (
        lambda m: _shas(m, pages_complete=False),
        0,
        "failure_reason",
        "  Incomplete: review thread",
    ),
    "suppressed": (_suppressed, 0, "suppressed_count", "1 active, 0 stale, 0 unknown; 1 without"),
    "closed": (_close, 0, "action", "PR #7: PR closed successfully"),
    "already-merged": (lambda m: _close(m, "MERGED"), 0, "action", "PR #7: PR already merged"),
    "unresolve-one": (_unresolve_one, 0, "ThreadId", "Thread PRRT_a is unresolved"),
    "unresolve-one-dry": (
        lambda m: _unresolve_one(m, "--dry-run"),
        0,
        "DryRun",
        "Dry run: would unresolve thread PRRT_a",
    ),
    "unresolve-all": (_unresolve_all, 0, "Unresolved", "PR #7: 2 unresolved, 0 failed"),
    "unresolve-all-dry": (
        lambda m: _unresolve_all(m, "--dry-run"),
        0,
        "ThreadIds",
        "Dry run: would unresolve 2 thread(s) on PR #7",
    ),
    "unresolve-none": (
        lambda m: _unresolve_all(m, threads=[]),
        0,
        "TotalResolved",
        "PR #7: no resolved threads",
    ),
    "reply": (_reply, 0, "comment_id", "Posted to PR #7: https://"),
    "reply-dry": (lambda m: _reply(m, "--dry-run"), 0, "endpoint", "would post 6 character(s)"),
    "reply-duplicate": (
        lambda m: _reply(m, duplicate=True),
        0,
        "reason",
        "Skipped a duplicate on PR #7",
    ),
    "reply-duplicate-dry": (
        lambda m: _reply(m, "--dry-run", duplicate=True),
        0,
        "reason",
        "Dry run: would skip a duplicate on PR #7",
    ),
}


@pytest.mark.parametrize("argv", [(), ("--output-format", "json")], ids=["auto", "json"])
@pytest.mark.parametrize("case", _CASES)
def test_stdout_is_one_json_object(case, argv, monkeypatch, capsys) -> None:
    factory, exit_code, key, _ = _CASES[case]

    expect_equal(factory(monkeypatch)(*argv), exit_code)
    # json.loads refuses any prose before or after the object.
    result = json.loads(capsys.readouterr().out)
    expect(key in result, f"no {key} in {result}")


@pytest.mark.parametrize("case", _CASES)
def test_human_output_is_a_summary_without_json(case, monkeypatch, capsys) -> None:
    factory, exit_code, _, text = _CASES[case]

    expect_equal(factory(monkeypatch)("--output-format", "human"), exit_code)
    out = capsys.readouterr().out
    expect(text in out, out)
    expect("{" not in out, out)


@pytest.mark.parametrize(
    "response",
    [
        {"repository": {"pullRequest": None}},
        RuntimeError("Could not resolve to a PullRequest with the number of 7."),
    ],
    ids=["null", "graphql-error"],
)
def test_merge_ready_exits_3_for_a_missing_pull_request(response, monkeypatch, capsys) -> None:
    """The exit code is the same in every format; only JSON output carries the envelope."""
    mod = _load("test_pr_merge_ready")
    _stub_repo(monkeypatch, mod)
    failed = isinstance(response, Exception)
    monkeypatch.setattr(
        mod, "gh_graphql", Mock(side_effect=response if failed else None, return_value=response)
    )

    with pytest.raises(SystemExit) as json_exit:
        mod.main(["--pull-request", "7", "--output-format", "json"])
    error = json.loads(capsys.readouterr().out)["Error"]
    expect_equal((json_exit.value.code, error["Type"]), (3, "NotFound"))

    with pytest.raises(SystemExit) as human_exit:
        mod.main(["--pull-request", "7", "--output-format", "human"])
    captured = capsys.readouterr()
    expect_equal((human_exit.value.code, captured.out), (3, ""))
    expect("PR #7 not found" in captured.err, captured.err)


def test_merge_ready_keeps_the_verdict_on_stderr_beside_the_json(monkeypatch, capsys) -> None:
    _merge_ready(monkeypatch)("--output-format", "json")

    err = capsys.readouterr().err
    expect("PR #7 is READY to merge" in err, err)


def test_a_failed_unresolve_exits_1_in_human_output(monkeypatch, capsys) -> None:
    mod = _load("unresolve_pr_review_thread")
    monkeypatch.setattr(mod, "assert_gh_authenticated", lambda: None)
    monkeypatch.setattr(mod, "gh_graphql", lambda *_: {})

    expect_equal(mod.main(["--thread-id", "PRRT_a", "--output-format", "human"]), 1)
    out = capsys.readouterr().out
    expect("Thread PRRT_a was not unresolved" in out, out)


@pytest.mark.parametrize(("fmt", "stream"), [("human", "out"), ("json", "err")])
def test_history_summary_counts_the_comments_it_leaves_out(fmt, stream, monkeypatch, capsys):
    mod = _load("get_thread_conversation_history")
    _stub_repo(monkeypatch, mod)
    info = {"ThreadId": "PRRT_x", "IsOutdated": True, "Path": "a.py", "Line": 3, "TotalComments": 7}
    comments = [{"body": f"body {n}", "author": {"login": "octocat"}} for n in range(6)]
    minimized = {"body": "spam", "isMinimized": True}
    monkeypatch.setattr(mod, "fetch_thread_comments", lambda _: (info, [*comments, minimized]))

    rc = mod.main(["--thread-id", "PRRT_x", "--output-format", fmt])

    expect_equal(rc, 0)
    expect_equal(
        getattr(capsys.readouterr(), stream).splitlines(),
        [
            "Thread Conversation: PRRT_x",
            "  Status: Unresolved (Outdated)",
            "  Path: a.py",
            "  Line: 3",
            "  Total Comments: 7",
            "  Hidden (minimized): 1 (use --include-minimized to show)",
            "",
            "Conversation:",
            *(f"  [{n + 1}] @octocat: body {n}" for n in range(5)),
            "  ... and 1 more comment(s)",
        ],
    )
