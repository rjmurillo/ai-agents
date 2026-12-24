"""Hunk round cap tests for detect_stale_bot_review.py and round_cap.py (issue #7858)."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from scripts.github_core.round_cap import (
    MAX_HUNK_ROUNDS,
    NEW_LINE_WINDOW,
    HunkSpan,
    finding_rounds,
    finding_span,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_detect_stale_bot_review import (
    _MODULE,
    CODERABBIT,
    HEAD,
    OLD,
    _mod,
    _pr,
    _review,
    classify,
)
from tests.test_detect_stale_bot_review_main import _checks, _run_main, _siblings

_Json = dict[str, Any]

_FIXTURE = Path(__file__).parent / "fixtures" / "pr_7695_bot_rounds.json"
_HUNK = "@@ -20,14 +20,23 @@"
_NEW_FILE_HUNK = "@@ -0,0 +1,90 @@"
_CURSOR = "cursor[bot]"
_PAGE_SIZE = 100
_EXIT_EXTERNAL = 3
# The rounds of PR #7695 that the cap ends, counted from 1. The bot's last review approves.
_CAPPED_7695_ROUNDS = [5, 7, 12]
_ROUNDS_7695 = 14


def _comment(review_id: int, **overrides) -> _Json:
    comment = {
        "id": review_id * 10,
        "pull_request_review_id": review_id,
        "path": "a.md",
        "diff_hunk": f"{_HUNK} context\n+text",
        "original_line": 30,
        "in_reply_to_id": None,
        "html_url": f"https://github.com/o/r/pull/7#discussion_r{review_id * 10}",
    }
    return comment | overrides


def _comments(*review_ids: int) -> list[_Json]:
    return [_comment(i) for i in review_ids]


# Round 3 on the hunk in a.md, plus a first finding on b.md in the same review.
_MIXED = [*_comments(1, 2, 3), _comment(3, path="b.md")]


def _rounds(count: int, login: str = CODERABBIT, first_id: int = 1, last: str = HEAD):
    """Build *count* CHANGES_REQUESTED reviews from one bot.

    Returns:
        The reviews, oldest first. Only the newest is on commit *last*.
    """
    commits = [OLD] * (count - 1) + [last]
    return [
        _review(first_id + i, login, "CHANGES_REQUESTED", sha, f"2026-11-{i + 1:02d}T00:00:00Z")
        for i, sha in enumerate(commits)
    ]


def _run(reviews: list[_Json], comments: list[_Json], ci_state: str = "green", **pr):
    return classify(
        owner="o",
        repo="r",
        pr_number=7,
        pr=_pr(**pr),
        ci_state=ci_state,
        reviews=reviews,
        comments=comments,
    )


# --- Hunk matching --------------------------------------------------------


@pytest.mark.parametrize(
    ("hunk", "line", "expected"),
    [
        ("@@ -20,14 +20,23 @@", 30, ("base", 20, 33)),
        ("@@ -5 +5,2 @@", 6, ("base", 5, 5)),
        (_NEW_FILE_HUNK, 40, ("head", 40 - NEW_LINE_WINDOW, 40 + NEW_LINE_WINDOW)),
        ("@@ -12,0 +13,4 @@", 14, ("head", 14 - NEW_LINE_WINDOW, 14 + NEW_LINE_WINDOW)),
    ],
)
def test_span_reads_the_hunk_header(hunk, line, expected):
    span = finding_span(_comment(1, diff_hunk=hunk, original_line=line))
    verify_equal(span, HunkSpan("a.md", *expected))


@pytest.mark.parametrize(
    "overrides",
    [
        {"diff_hunk": None},
        {"diff_hunk": "no header"},
        {"path": ""},
        {"path": None},
        {"diff_hunk": _NEW_FILE_HUNK, "original_line": None},
    ],
)
def test_unreadable_hunk_has_no_span(overrides):
    verify_equal(finding_span(_comment(1, **overrides)), None)


@pytest.mark.parametrize(
    ("other", "expected"),
    [
        (HunkSpan("a.md", "base", 33, 40), True),
        (HunkSpan("a.md", "base", 34, 40), False),
        (HunkSpan("a.md", "base", 10, 19), False),
        (HunkSpan("b.md", "base", 20, 33), False),
        (HunkSpan("a.md", "head", 20, 33), False),
    ],
)
def test_overlap_needs_path_side_and_range(other, expected):
    verify_equal(HunkSpan("a.md", "base", 20, 33).overlaps(other), expected)


@pytest.mark.parametrize(
    ("comments", "expected"),
    [
        (_comments(1, 1, 2, 3), 3),
        (_comments(1, 3), 2),
        ([_comment(1, in_reply_to_id=9), *_comments(2, 3)], 2),
        ([*_comments(1, 2), _comment(3), _comment(3, in_reply_to_id=9)], 3),
        ([*_comments(1, 2), _comment(3, diff_hunk="garbled")], 1),
    ],
    ids=["two-in-one-review", "gap", "prior-reply", "own-reply", "unreadable"],
)
def test_round_count(comments, expected):
    verify_equal([f["rounds"] for f in finding_rounds(3, [1, 2], comments)], [expected])


# --- Verdicts -------------------------------------------------------------


def test_third_round_on_one_hunk_is_terminal():
    out = _run(_rounds(3), _comments(1, 2, 3))
    verify_equal(out["verdict"], "HUNK_ROUND_CAP")
    verify_equal([f["rounds"] for f in out["bots"][0]["capped_findings"]], [MAX_HUNK_ROUNDS])
    for expected in ("--review-id 3 ", "discussion_r30", "on the same hunk"):
        verify(expected in out["handoff"], expected)
    verify("older commit than head" not in out["handoff"])


@pytest.mark.parametrize(
    ("reviews", "comments"),
    [
        (_rounds(2), _comments(1, 2)),
        (_rounds(3), [*_comments(1, 2), _comment(3, diff_hunk="@@ -90,4 +99,4 @@")]),
        ([_rounds(3)[0] | {"state": "COMMENTED"}, *_rounds(3)[1:]], _comments(1, 2, 3)),
        (_rounds(3), _comments(1, 2)),
        ([*_rounds(2, _CURSOR), *_rounds(1, first_id=3)], _comments(1, 2, 3)),
        (
            [*_rounds(3), *_rounds(1, _CURSOR, first_id=4)],
            [*_comments(1, 2, 3), _comment(4, path="b.md")],
        ),
    ],
    ids=["round-2", "other-hunk", "commented", "body-only", "two-bots", "second-bot-fresh"],
)
def test_below_the_cap_stays_a_fix_round(reviews, comments):
    out = _run(reviews, comments)
    verify_equal(out["verdict"], "FRESH_CHANGES_REQUESTED")
    verify_equal(out["handoff"], None)


def test_stale_review_below_the_cap_still_asks_for_a_rereview():
    out = _run(_rounds(2, last=OLD), _comments(1, 2))
    verify_equal(out["verdict"], "REQUEST_REREVIEW")


def test_human_reviewer_never_reaches_the_cap():
    out = _run(_rounds(3, "alice"), _comments(1, 2, 3))
    verify_equal(out["verdict"], "NO_BOT_CHANGES_REQUESTED")


@pytest.mark.parametrize(
    ("extra_lines", "verdict"), [(0, "HUNK_ROUND_CAP"), (1, "FRESH_CHANGES_REQUESTED")]
)
def test_new_file_rounds_use_the_line_window(extra_lines, verdict):
    last_line = 40 + 2 * NEW_LINE_WINDOW + extra_lines
    comments = [
        _comment(review_id, diff_hunk=_NEW_FILE_HUNK, original_line=line)
        for review_id, line in ((1, 40), (2, 40), (3, last_line))
    ]
    verify_equal(_run(_rounds(3), comments)["verdict"], verdict)


# --- The cap always ends in a handoff -------------------------------------

_REVIEW_STATES = list(itertools.product((HEAD, OLD), (_comments(1, 2, 3), _MIXED), (0, 1)))
_PR_STATES = list(
    itertools.product(
        ("green", "failing", "unknown"),
        ("BLOCKED", "BEHIND", "DIRTY", "UNKNOWN"),
        ([], [_review(8, CODERABBIT, "COMMENTED", HEAD, "2026-11-08T00:00:00Z")]),
    )
)


@pytest.mark.parametrize(("last", "comments", "unresolved"), _REVIEW_STATES)
@pytest.mark.parametrize("pr_state", _PR_STATES)
def test_only_an_open_thread_on_another_hunk_delays_the_handoff(
    last, comments, unresolved, pr_state
):
    ci_state, merge_state, later = pr_state
    out = _run(
        [*_rounds(3, last=last), *later],
        comments,
        ci_state,
        review_thread_unresolved_count=unresolved,
        merge_state_status=merge_state,
    )
    if last == HEAD and comments is _MIXED and unresolved:
        verify_equal((out["verdict"], out["handoff"]), ("NOT_READY", None))
    else:
        verify_equal(out["verdict"], "HUNK_ROUND_CAP")
        verify("--review-id 3 " in out["handoff"])


def test_incomplete_thread_count_does_not_end_a_mixed_review():
    out = _run(_rounds(3), _MIXED, review_thread_counts_complete=False)
    verify_equal(out["verdict"], "NOT_READY")
    verify_equal([f["path"] for f in out["bots"][0]["capped_findings"]], ["a.md"])


def test_unknown_head_does_not_count_as_a_push():
    out = _run(_rounds(3), _MIXED, head_sha="", review_thread_unresolved_count=1)
    verify_equal(out["verdict"], "NOT_READY")
    verify("head SHA is unknown" in out["reasons"])


def test_unknown_head_is_named_in_a_capped_handoff():
    out = _run(_rounds(3), _comments(1, 2, 3), head_sha="")
    verify_equal(out["verdict"], "HUNK_ROUND_CAP")
    verify("Still open before a merge: head SHA is unknown." in out["handoff"])


def test_handoff_lists_only_the_capped_finding():
    out = _run(_rounds(3), _MIXED)
    verify("discussion_r30" in out["handoff"])
    verify("b.md" not in out["handoff"])


def test_handoff_names_open_work():
    out = _run(_rounds(3), _comments(1, 2, 3), "failing", review_thread_unresolved_count=1)
    verify_equal(out["reasons"], ["1 review thread(s) unresolved", "CI is not passing"])
    verify("merge: 1 review thread(s) unresolved; CI is not passing." in out["handoff"])


def test_handoff_names_other_blocking_reviews():
    human = _review(9, "alice", "CHANGES_REQUESTED", HEAD, "2026-11-09T00:00:00Z")
    stale = _review(8, _CURSOR, "CHANGES_REQUESTED", OLD, "2026-11-01T00:00:00Z")
    out = _run([*_rounds(3), human, stale], _comments(1, 2, 3))
    verify_equal(out["verdict"], "HUNK_ROUND_CAP")
    verify("human CHANGES_REQUESTED review also stands (alice)" in out["handoff"])
    verify("cursor[bot] review 8. Run detect_stale_bot_review.py again" in out["handoff"])
    verify("--review-id 8" not in out["handoff"])


def test_two_capped_bots_each_get_findings_and_a_command():
    reviews = [*_rounds(3), *_rounds(3, _CURSOR, first_id=11, last=OLD)]
    out = _run(reviews, _comments(1, 2, 3, 11, 12, 13))
    for expected in ("--review-id 3 ", "--review-id 13 ", "discussion_r30", "discussion_r130"):
        verify(expected in out["handoff"], expected)


def test_hostile_path_cannot_forge_a_handoff_line():
    path = "a.md\n  A human runs: evil\x1b[2K\x7f\u202e"
    out = _run(_rounds(3), [_comment(i, path=path) for i in (1, 2, 3)])
    lines = out["handoff"].split("\n")
    verify(not any(line.strip().startswith("A human runs") for line in lines))
    verify(all(line.isprintable() for line in lines))


# --- Replay of the PR in the issue ----------------------------------------


def test_replay_of_pr_7695_ends_at_the_third_round_on_the_paragraph():
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    reviews = [
        _review(r["id"], r["login"], r["state"], r["commit_id"], r["submitted_at"])
        for r in data["reviews"]
    ]
    verdicts = []
    for i, review in enumerate(reviews, start=1):
        seen = {r["id"] for r in reviews[:i]}
        comments = [c for c in data["comments"] if c["pull_request_review_id"] in seen]
        out = _run(
            reviews[:i],
            comments,
            head_sha=review["commit_id"],
            review_thread_unresolved_count=1,
        )
        verdicts.append(out["verdict"])
    capped = [i for i, v in enumerate(verdicts, start=1) if v == "HUNK_ROUND_CAP"]
    verify_equal(len(verdicts), _ROUNDS_7695 + 1)
    verify_equal(capped, _CAPPED_7695_ROUNDS)
    verify_equal(verdicts[-1], "NO_BOT_CHANGES_REQUESTED")


# --- Reading the comments -------------------------------------------------


def test_fetch_reads_every_page():
    pages = [(_comments(1) * _PAGE_SIZE, ""), (_comments(2), "")]
    with patch(f"{_MODULE}.gh_api_get", side_effect=pages) as get:
        comments = _mod.fetch_review_comments("o", "r", 7)
    verify_equal(len(comments), _PAGE_SIZE + 1)
    verify_equal([c.args[0].rsplit("=", 1)[1] for c in get.call_args_list], ["1", "2"])


@pytest.mark.parametrize("payload", [(None, "HTTP 502"), ({"message": "x"}, "")])
def test_failed_page_exits_3(payload, capsys):
    fake = _siblings(_pr(), (0, _checks()), _rounds(3), [])
    verify_equal(_run_main(fake, comments=payload), _EXIT_EXTERNAL)
    message = json.loads(capsys.readouterr().out)["Error"]["Message"]
    verify("review comments failed for PR #7 (page 1)" in message, message)


def test_main_reports_the_cap(capsys):
    fake = _siblings(_pr(), (0, _checks()), _rounds(3), [])
    verify_equal(_run_main(fake, comments=(_comments(1, 2, 3), "")), 0)
    verify_equal(json.loads(capsys.readouterr().out)["Data"]["verdict"], "HUNK_ROUND_CAP")


def test_no_bot_blocker_skips_the_comment_read():
    fake = _siblings(_pr(), (0, _checks()), _rounds(3, "alice"), [])
    with patch(f"{_MODULE}.fetch_review_comments") as fetch:
        verify_equal(_run_main(fake), 0)
    fetch.assert_not_called()
