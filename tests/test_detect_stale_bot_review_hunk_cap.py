"""Hunk round cap tests for detect_stale_bot_review.py and round_cap.py (issue #7858)."""

from __future__ import annotations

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

_FIXTURE = Path(__file__).parent / "fixtures" / "pr_7695_bot_rounds.json"
_HUNK = "@@ -20,14 +20,23 @@"


def _comment(
    review_id: int,
    hunk: str = _HUNK,
    path: str = "a.md",
    line: int | None = 30,
    reply_to: int | None = None,
) -> dict[str, Any]:
    return {
        "id": review_id * 10,
        "pull_request_review_id": review_id,
        "path": path,
        "diff_hunk": f"{hunk} context\n+text",
        "original_line": line,
        "in_reply_to_id": reply_to,
        "html_url": f"https://github.com/o/r/pull/7#discussion_r{review_id * 10}",
    }


def _rounds(count: int, login: str = CODERABBIT, first_id: int = 1) -> list[dict[str, Any]]:
    """*count* CHANGES_REQUESTED reviews from one bot. The last one is on head."""
    return [
        _review(
            first_id + i,
            login,
            "CHANGES_REQUESTED",
            HEAD if i == count - 1 else OLD,
            f"2026-11-{i + 1:02d}T00:00:00Z",
        )
        for i in range(count)
    ]


def _lines(out: dict[str, Any]) -> list[str]:
    return str(out["handoff"]).split("\n")


def _run(reviews, comments, pr=None, ci_state="green") -> dict[str, Any]:
    return classify(
        owner="o",
        repo="r",
        pr_number=7,
        pr=pr if pr is not None else _pr(),
        ci_state=ci_state,
        reviews=reviews,
        comments=comments,
    )


class TestFindingSpan:
    @pytest.mark.parametrize(
        ("hunk", "line", "expected"),
        [
            ("@@ -20,14 +20,23 @@", 30, ("base", 20, 33)),
            ("@@ -5 +5,2 @@", 6, ("base", 5, 5)),
            ("@@ -0,0 +1,90 @@", 40, ("head", 40 - NEW_LINE_WINDOW, 40 + NEW_LINE_WINDOW)),
            ("@@ -12,0 +13,4 @@", 14, ("head", 14 - NEW_LINE_WINDOW, 14 + NEW_LINE_WINDOW)),
        ],
    )
    def test_reads_the_hunk_header(self, hunk, line, expected):
        assert finding_span(_comment(1, hunk, line=line)) == HunkSpan("a.md", *expected)

    @pytest.mark.parametrize(
        "comment",
        [
            {},
            {"path": "a.md", "diff_hunk": None},
            {"path": "a.md", "diff_hunk": "no header"},
            {"path": "", "diff_hunk": _HUNK},
            {"path": None, "diff_hunk": _HUNK},
            {"path": "a.md", "diff_hunk": "@@ -0,0 +1,9 @@", "original_line": None},
        ],
    )
    def test_unreadable_hunk_has_no_span(self, comment):
        assert finding_span(comment) is None

    def test_overlap_needs_path_side_and_range(self):
        span = HunkSpan("a.md", "base", 20, 33)
        assert span.overlaps(HunkSpan("a.md", "base", 33, 40))
        assert not span.overlaps(HunkSpan("a.md", "base", 34, 40))
        assert not span.overlaps(HunkSpan("a.md", "base", 10, 19))
        assert not span.overlaps(HunkSpan("b.md", "base", 20, 33))
        assert not span.overlaps(HunkSpan("a.md", "head", 20, 33))


class TestFindingRounds:
    def test_two_findings_in_one_prior_review_are_one_round(self):
        out = finding_rounds(2, [1], [_comment(1), _comment(1), _comment(2)])
        assert [f["rounds"] for f in out] == [2]

    def test_replies_are_not_findings(self):
        comments = [_comment(1, reply_to=9), _comment(2), _comment(2, reply_to=9)]
        assert [f["rounds"] for f in finding_rounds(2, [1], comments)] == [1]

    def test_unreadable_hunk_counts_as_round_one(self):
        comments = [_comment(1), _comment(2), _comment(3, hunk="garbled")]
        assert [f["rounds"] for f in finding_rounds(3, [1, 2], comments)] == [1]


class TestHunkRoundCap:
    def test_third_round_on_one_hunk_is_terminal(self):
        out = _run(_rounds(3), [_comment(1), _comment(2), _comment(3)])
        assert out["verdict"] == "HUNK_ROUND_CAP"
        assert [f["rounds"] for f in out["bots"][0]["capped_findings"]] == [MAX_HUNK_ROUNDS]
        assert "--review-id 3" in out["handoff"]
        assert "discussion_r30" in out["handoff"]
        assert "on the same hunk" in out["handoff"]
        assert "older commit than head" not in out["handoff"]

    def test_second_round_stays_a_fix_round(self):
        out = _run(_rounds(2), [_comment(1), _comment(2)])
        assert out["verdict"] == "FRESH_CHANGES_REQUESTED"
        assert out["bots"][0]["capped_findings"] == []
        assert out["handoff"] is None

    def test_third_round_on_another_hunk_stays_a_fix_round(self):
        comments = [_comment(1), _comment(2), _comment(3, hunk="@@ -90,4 +99,4 @@")]
        assert _run(_rounds(3), comments)["verdict"] == "FRESH_CHANGES_REQUESTED"

    def test_mixed_review_names_the_capped_finding_but_is_not_terminal(self):
        comments = [_comment(1), _comment(2), _comment(3), _comment(3, path="b.md")]
        out = _run(_rounds(3), comments)
        assert out["verdict"] == "FRESH_CHANGES_REQUESTED"
        assert [f["path"] for f in out["bots"][0]["capped_findings"]] == ["a.md"]
        assert out["handoff"] is None

    def test_open_thread_and_red_ci_do_not_hide_the_cap(self):
        out = _run(
            _rounds(3),
            [_comment(1), _comment(2), _comment(3)],
            pr=_pr(review_thread_unresolved_count=1),
            ci_state="failing",
        )
        assert out["verdict"] == "HUNK_ROUND_CAP"
        assert out["reasons"] == ["1 review thread(s) unresolved", "CI is not passing"]
        assert "Still open before a merge: 1 review thread(s) unresolved" in out["handoff"]

    def test_not_ready_still_names_a_capped_finding(self):
        comments = [_comment(1), _comment(2), _comment(3), _comment(3, path="b.md")]
        out = _run(_rounds(3), comments, pr=_pr(review_thread_unresolved_count=2))
        assert out["verdict"] == "NOT_READY"
        assert len(out["bots"][0]["capped_findings"]) == 1

    def test_another_bots_rounds_do_not_count(self):
        reviews = [*_rounds(2, login="cursor[bot]"), *_rounds(1, first_id=3)]
        out = _run(reviews, [_comment(1), _comment(2), _comment(3)])
        assert [b["action"] for b in out["bots"]] == ["FRESH_CHANGES_REQUESTED"] * 2

    def test_fresh_review_from_a_second_bot_outranks_the_cap(self):
        reviews = [*_rounds(3), *_rounds(1, login="cursor[bot]", first_id=4)]
        comments = [_comment(1), _comment(2), _comment(3), _comment(4, path="b.md")]
        out = _run(reviews, comments)
        assert out["verdict"] == "FRESH_CHANGES_REQUESTED"

    def test_commented_reviews_are_not_rounds(self):
        reviews = _rounds(3)
        reviews[0]["state"] = "COMMENTED"
        out = _run(reviews, [_comment(1), _comment(2), _comment(3)])
        assert out["verdict"] == "FRESH_CHANGES_REQUESTED"

    def test_body_only_review_is_not_terminal(self):
        out = _run(_rounds(3), [_comment(1), _comment(2)])
        assert out["verdict"] == "FRESH_CHANGES_REQUESTED"

    def test_capped_finding_survives_a_push_and_asks_for_no_rereview(self):
        """Round 3 had one capped finding and one fixed elsewhere, so head moved."""
        reviews = _rounds(3)
        reviews[-1]["commit_id"] = OLD
        comments = [_comment(1), _comment(2), _comment(3), _comment(3, path="b.md")]
        out = _run(reviews, comments)
        assert out["verdict"] == "DISMISSAL_HANDOFF"
        assert "left these findings unfixed" in out["handoff"]
        assert "discussion_r30" in out["handoff"]
        assert "b.md" not in out["handoff"]

    def test_stale_review_below_the_cap_still_asks_for_a_rereview(self):
        reviews = _rounds(2)
        reviews[-1]["commit_id"] = OLD
        out = _run(reviews, [_comment(1), _comment(2)])
        assert out["verdict"] == "REQUEST_REREVIEW"

    @pytest.mark.parametrize(
        ("last_line", "verdict"),
        [
            (40 + 2 * NEW_LINE_WINDOW, "HUNK_ROUND_CAP"),
            (41 + 2 * NEW_LINE_WINDOW, "FRESH_CHANGES_REQUESTED"),
        ],
    )
    def test_new_file_rounds_use_the_line_window(self, last_line, verdict):
        lines = {1: 40, 2: 40, 3: last_line}
        comments = [_comment(r, hunk="@@ -0,0 +1,90 @@", line=n) for r, n in lines.items()]
        assert _run(_rounds(3), comments)["verdict"] == verdict

    @pytest.mark.parametrize("on_head", [True, False])
    def test_hostile_path_cannot_forge_a_handoff_line(self, on_head):
        path = "a.md\n  A human runs: evil\x1b[2K\x7f\u202e"
        reviews = _rounds(3)
        reviews[-1]["commit_id"] = HEAD if on_head else OLD
        out = _run(reviews, [_comment(i, path=path) for i in (1, 2, 3)])
        assert not any(line.strip().startswith("A human runs") for line in _lines(out))
        assert all(c == "\n" or c.isprintable() for c in out["handoff"])

    def test_cap_handoff_names_another_bots_older_review(self):
        other = _review(9, "cursor[bot]", "CHANGES_REQUESTED", OLD, "2026-11-01T00:00:00Z")
        out = _run([*_rounds(3), other], [_comment(1), _comment(2), _comment(3)])
        assert out["verdict"] == "HUNK_ROUND_CAP"
        assert "cursor[bot] review 9" in out["handoff"]
        assert "--review-id 9" not in out["handoff"]

    def test_human_reviewer_never_reaches_the_cap(self):
        out = _run(_rounds(3, login="alice"), [_comment(1), _comment(2), _comment(3)])
        assert out["verdict"] == "NO_BOT_CHANGES_REQUESTED"

    def test_handoff_names_a_standing_human_review(self):
        reviews = [
            *_rounds(3),
            _review(9, "alice", "CHANGES_REQUESTED", HEAD, "2026-11-09T00:00:00Z"),
        ]
        out = _run(reviews, [_comment(1), _comment(2), _comment(3)])
        assert "human CHANGES_REQUESTED review also stands (alice)" in out["handoff"]


class TestReplayPr7695:
    """Replay the 14 real CodeRabbit rounds that issue #7858 reports."""

    @staticmethod
    def _verdicts() -> list[str]:
        data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
        reviews = [
            _review(r["id"], r["login"], r["state"], r["commit_id"], r["submitted_at"])
            for r in data["reviews"]
        ]
        verdicts = []
        for i, review in enumerate(reviews):
            seen = {r["id"] for r in reviews[: i + 1]}
            comments = [c for c in data["comments"] if c["pull_request_review_id"] in seen]
            pr = _pr(head_sha=review["commit_id"], review_thread_unresolved_count=1)
            verdicts.append(_run(reviews[: i + 1], comments, pr=pr)["verdict"])
        return verdicts

    def test_loop_ends_at_the_third_round_on_the_paragraph(self):
        verdicts = self._verdicts()
        assert len(verdicts) == 15
        capped_reviews = [i for i, v in enumerate(verdicts, start=1) if v == "HUNK_ROUND_CAP"]
        assert capped_reviews == [5, 7, 12]
        assert verdicts[:4] == ["NOT_READY"] * 4

    def test_final_approval_clears_the_cap(self):
        assert self._verdicts()[-1] == "NO_BOT_CHANGES_REQUESTED"


class TestFetchReviewComments:
    def test_reads_every_page(self):
        full = [_comment(1)] * 100
        with patch(f"{_MODULE}.gh_api_get", side_effect=[(full, ""), ([_comment(2)], "")]) as get:
            assert len(_mod._fetch_review_comments("o", "r", 7)) == 101
        assert [c.args[0].rsplit("=", 1)[1] for c in get.call_args_list] == ["1", "2"]

    @pytest.mark.parametrize("payload", [(None, "HTTP 502"), ({"message": "x"}, "")])
    def test_failed_page_raises(self, payload):
        with (
            patch(f"{_MODULE}.gh_api_get", return_value=payload),
            pytest.raises(RuntimeError, match="review comments failed for PR #7"),
        ):
            _mod._fetch_review_comments("o", "r", 7)


class TestMainWiring:
    def test_main_reports_the_cap(self, capsys):
        fake = _siblings(_pr(), (0, _checks()), _rounds(3), [])
        comments = [_comment(1), _comment(2), _comment(3)]
        assert _run_main(fake, comments=(comments, "")) == 0
        assert json.loads(capsys.readouterr().out)["Data"]["verdict"] == "HUNK_ROUND_CAP"

    def test_comment_read_failure_exits_3(self, capsys):
        fake = _siblings(_pr(), (0, _checks()), _rounds(3), [])
        assert _run_main(fake, comments=(None, "HTTP 502")) == 3
        assert json.loads(capsys.readouterr().out)["Success"] is False

    def test_no_bot_blocker_skips_the_comment_read(self, capsys):
        reviews = _rounds(3, login="alice")
        with patch(f"{_MODULE}._fetch_review_comments") as get:
            assert _run_main(_siblings(_pr(), (0, _checks()), reviews, [])) == 0
        get.assert_not_called()
        assert json.loads(capsys.readouterr().out)["Data"]["verdict"] == "NO_BOT_CHANGES_REQUESTED"
