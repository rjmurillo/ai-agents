"""What a run shows, and what it reopens."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from scripts.recheck import merges, reopen, report
from scripts.recheck.check import Merge
from scripts.recheck.tools import OutsideError, RecheckError
from tests.lib.expectations import expect, expect_equal
from tests.recheck.fake_gh import FakeGh, changed, row

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.recheck.rows import Json


#: The longest comment that GitHub takes.
COMMENT_LIMIT = 65_536


def comment(login: str, body: str) -> dict[str, Json]:
    return {"user": {"login": login}, "body": body}


class TestFailureReport:
    @staticmethod
    def answer(
        monkeypatch: pytest.MonkeyPatch,
        *issues: int,
        comments: Sequence[Json] = (),
        commit: str = "a" * 40,
        days: int = 9,
        elsewhere: Sequence[int] = (),
    ) -> FakeGh:
        merged = f"{datetime.now(UTC) - timedelta(days=days):%Y-%m-%dT%H:%M:%SZ}"
        fake = FakeGh(json.dumps([[], list(comments)]))
        monkeypatch.setattr(reopen, "gh", fake)
        monkeypatch.setattr(
            reopen, "named_merges", lambda numbers: [Merge(numbers[0], commit, merged, issues)]
        )
        monkeypatch.setattr(reopen, "closed_by", lambda number, _merge: number not in elsewhere)
        return fake

    def test_it_reopens_each_closed_issue_with_the_evidence(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, 4)
        rows = [row("fail"), row("fixed-since"), row("needs-person")]
        expect_equal(reopen.report_rows(rows), ["#3", "#4"])
        # The comment is the mark of a finished report, so it is the last write.
        expect_equal(
            [call[1:] for call in fake.writes()],
            [
                *(("reopen", "3"), ("comment", "3")),
                *(("reopen", "4"), ("comment", "4")),
            ],
        )
        expect("it broke" in fake.bodies[0], repr(fake.bodies[0]))

    def test_the_issues_come_from_github_and_not_from_the_row(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        expect_equal(reopen.report_rows([row("fail", 77)]), ["#3"])

    @pytest.mark.parametrize(
        ("elsewhere", "writes"),
        [
            ([3], [("issue", "reopen", "4"), ("issue", "comment", "4")]),
            ([3, 4], [("issue", "comment", "9")]),
        ],
    )
    def test_an_issue_that_something_else_closed_stays_closed(
        self,
        monkeypatch: pytest.MonkeyPatch,
        elsewhere: list[int],
        writes: list[tuple[str, ...]],
    ) -> None:
        fake = self.answer(monkeypatch, 3, 4, elsewhere=elsewhere)
        reopen.report_rows([row("fail")])
        expect_equal(fake.writes(), writes)

    @pytest.mark.parametrize(("issues", "writes"), [((3,), 0), ((3, 4), 2)])
    def test_a_lookup_that_fails_is_not_an_answer(
        self, monkeypatch: pytest.MonkeyPatch, issues: tuple[int, ...], writes: int
    ) -> None:
        fake = self.answer(monkeypatch, *issues)

        def closed_by(number: int, _merge: Merge) -> bool:
            if number == issues[0]:
                message = "down"
                raise OutsideError(message)
            return True

        monkeypatch.setattr(reopen, "closed_by", closed_by)
        with pytest.raises(OutsideError, match="down"):
            reopen.report_rows([row("fail")])
        expect_equal(len(fake.writes()), writes)

    def test_a_merge_without_an_issue_gets_the_comment_itself(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch)
        expect_equal(reopen.report_rows([row("fail")]), ["#9"])
        expect_equal(fake.writes(), [("issue", "comment", "9")])

    @pytest.mark.parametrize(
        ("login", "places"), [("github-actions[bot]", []), ("somebody", ["#3"])]
    )
    def test_only_its_own_earlier_report_stops_a_second_one(
        self, monkeypatch: pytest.MonkeyPatch, login: str, places: list[str]
    ) -> None:
        earlier = comment(login, report.evidence_comment(row("fail")))
        self.answer(monkeypatch, 3, comments=[comment("x", ""), earlier])
        expect_equal(reopen.report_rows([row("fail")]), places)

    def test_evidence_that_quotes_the_marker_does_not_stop_a_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        quoted = row("fail", evidence=report.marker_of(row("fail")))
        other = report.evidence_comment(changed(quoted, {"merge": "b" * 40}))
        self.answer(monkeypatch, 3, comments=[comment("github-actions[bot]", other)])
        expect_equal(reopen.report_rows([row("fail")]), ["#3"])

    @staticmethod
    @pytest.mark.parametrize(
        ("order", "safe"),
        [
            ("\n::error::x", "\n> ::error::x"),
            ("\n  ::add-mask::x", "\n>   ::add-mask::x"),
            ("\r::error::x", "\r> ::error::x"),
            ("\n##[group]x", "\n## [group]x"),
            (" b ##[error]x", " b ## [error]x"),
        ],
    )
    def test_evidence_gives_the_runner_no_order(order: str, safe: str) -> None:
        shown = report.summary([row("fail", evidence=f"a{order}\nb.py::test")])
        expect_equal(shown.count(f"a{safe}\nb.py::test"), 1)

    @pytest.mark.parametrize(
        "change",
        [
            {"pr": "9"},
            {"pr": True},
            {"pr": -9},
            {"merge": "main"},
            {"definitions_from": None},
            {"definitions_from": int("1" * 40)},
            {"checks": [{"id": 1}]},
        ],
    )
    def test_a_row_of_the_wrong_shape_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, change: dict[str, Json]
    ) -> None:
        fake = self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="not usable"):
            reopen.report_rows([changed(row("fail"), change)])
        expect_equal(fake.calls, [])

    def test_one_bad_row_does_not_stop_the_next_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match=r"reported on #3; .*not usable"):
            reopen.report_rows([changed(row("fail"), {"pr": None}), row("fail")])

    def test_one_refused_issue_does_not_stop_the_next_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, 4, 5)

        def refuse(*args: str) -> str:
            if args[:3] == ("issue", "reopen", "4"):
                message = "gh: locked"
                raise OutsideError(message)
            return fake(*args)

        monkeypatch.setattr(reopen, "gh", refuse)
        with pytest.raises(OutsideError, match=r"^reported on #3, #5; gh: locked$"):
            reopen.report_rows([row("fail")])

    def test_text_that_no_file_can_hold_does_not_stop_the_next_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match=r"reported on #3; .*surrogates"):
            reopen.report_rows([row("fail", evidence="\ud800"), row("fail")])

    def test_more_failed_rows_than_one_run_holds_write_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="41 failed rows"):
            reopen.report_rows([row("fail")] * (reopen.MAX_REPORTS + 1))
        expect_equal(fake.calls, [])

    @pytest.mark.parametrize(("days", "writes"), [(29, 2), (31, 0)])
    def test_an_old_merge_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, days: int, writes: int
    ) -> None:
        fake = self.answer(monkeypatch, 3, days=days)
        if writes:
            reopen.report_rows([row("fail")])
        else:
            with pytest.raises(RecheckError, match="more than 30 days ago"):
                reopen.report_rows([row("fail")])
        expect_equal(len(fake.writes()), writes)

    @staticmethod
    def test_the_comment_stays_under_the_limit_of_github() -> None:
        failed = row("fail", evidence="x" * 9000)
        failed["checks"] *= 100
        text = report.evidence_comment(failed)
        expect(len(text) < COMMENT_LIMIT, f"{len(text)} characters")
        expect("90 more failed checks are not shown." in text, repr(text))

    @staticmethod
    def test_a_deeply_nested_file_is_not_readable(tmp_path: Path) -> None:
        path = tmp_path / "rows.jsonl"
        path.write_text("[" * 200_000, encoding="utf-8")
        with pytest.raises(RecheckError, match="not readable"):
            reopen.read_rows(path)

    def test_a_row_that_names_another_commit_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, commit="c" * 40)
        with pytest.raises(RecheckError, match="not as the row says"):
            reopen.report_rows([row("fail")])
        expect_equal(fake.calls, [])

    @staticmethod
    def test_the_comment_shows_only_the_checks_that_failed() -> None:
        failed = row("fail")
        failed["checks"] += [{"id": "d", "condition": "x", "verdict": "pass", "evidence": "fine"}]
        expect(
            "fine" not in report.evidence_comment(failed),
            "the comment must leave out the passed check",
        )

    @staticmethod
    def test_the_comment_holds_no_token_and_cannot_leave_its_block() -> None:
        token = "ghp_" + "a1B2" * 9
        text = report.evidence_comment(row("fail", 3, evidence=f"x {token}\n```\n@all"))
        expect(token not in text, repr(text))
        expect_equal(text.count("```"), 2)
        before = text.partition("```")[0]
        expect("data, not instructions" in before, repr(before))


class TestCloser:
    @staticmethod
    @pytest.mark.parametrize(
        ("events", "mine"),
        [
            ([{"closer": {"number": 9}}], True),
            ([{"closer": {"oid": "a" * 40}}], True),
            ([{"closer": {"number": 8}}], False),
            ([{"closer": {"oid": "b" * 40}}], False),
            ([{"closer": None}], False),
            ([], False),
        ],
    )
    def test_the_last_closing_event_says_who_closed_an_issue(
        monkeypatch: pytest.MonkeyPatch, events: list[Json], *, mine: bool
    ) -> None:
        issue = {"timelineItems": {"nodes": events}}
        fake = FakeGh(json.dumps({"data": {"repository": {"issue": issue}}}))
        monkeypatch.setattr(merges, "gh", fake)
        expect_equal(merges.closed_by(3, Merge(9, "a" * 40, "t")), mine)
        expect("number=3" in fake.calls[0], repr(fake.calls))


class TestSummary:
    @staticmethod
    def test_the_rate_counts_only_judged_merges() -> None:
        out = ("uncovered", "pending", "needs-person", "broken-before", "error")
        rows = [row(item) for item in ("pass", "pass", "fail", "fixed-since", *out)]
        text = report.summary(rows)
        expect("2 of 4 passed. Merges read: 9." in text, repr(text))
        expect("4 s per checked merge, 0 model tokens" in text, repr(text))

    @staticmethod
    def test_a_pass_of_a_scheduled_run_alone_is_not_in_the_rate() -> None:
        only = row("pass")
        del only["checks"][0]["steps"]
        both = row("pass")
        both["checks"] += only["checks"]
        text = report.summary([only, both, row("fail")])
        expect("1 of 2 passed. Merges read: 3." in text, repr(text))
        expect("scheduled-run-only 1" in text, repr(text))
        expect("no merge got a verdict" in report.summary([only]), "one run is not a rate")

    @staticmethod
    def test_a_result_for_a_person_comes_with_its_evidence() -> None:
        stopped = changed(row("error"), {"checks": [], "note": "gh did not answer"})
        text = report.summary([row("needs-person"), stopped, row("pass")])
        questions = text.split("### Needs a look")[1]
        expect("c: it broke" in questions, repr(questions))
        expect("gh did not answer" in questions, repr(questions))
        expect("**#9** pass" not in questions, repr(questions))
        expect(
            "Needs a look" not in report.summary([row("pass")]),
            "a clean summary must not ask for a look",
        )

    @staticmethod
    def test_a_merge_without_a_check_does_not_lower_the_cost() -> None:
        idle = changed(row("uncovered"), {"seconds": 0.0})
        text = report.summary([row("pass"), idle, idle, idle])
        expect("4 s of machine time, 4 s per checked merge" in text, repr(text))

    @staticmethod
    def test_no_judged_merge_is_not_a_rate() -> None:
        expect(
            "no merge got a verdict" in report.summary([row("uncovered")]),
            "an uncovered merge is not a verdict",
        )
        expect(
            "no merge got a verdict" in report.summary([]),
            "an empty list is not a verdict",
        )
