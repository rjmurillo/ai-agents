"""What a run shows, and what it reopens."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts.recheck import reopen, report
from scripts.recheck.check import Merge
from scripts.recheck.tools import RecheckError
from tests.recheck.fake_gh import FakeGh, row


def comment(login: str, body: str) -> dict[str, Any]:
    return {"user": {"login": login}, "body": body}


class TestFailureReport:
    @staticmethod
    def answer(
        monkeypatch: pytest.MonkeyPatch,
        *issues: int,
        comments: Any = (),
        commit: str = "a" * 40,
        days: int = 9,
    ) -> FakeGh:
        merged = f"{datetime.now(UTC) - timedelta(days=days):%Y-%m-%dT%H:%M:%SZ}"
        fake = FakeGh(json.dumps([[], list(comments)]))
        monkeypatch.setattr(reopen, "gh", fake)
        monkeypatch.setattr(
            reopen, "named_merges", lambda numbers: [Merge(numbers[0], commit, merged, issues)]
        )
        return fake

    def test_it_reopens_each_closed_issue_with_the_evidence(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, 4)
        rows = [row("fail"), row("fixed-since"), row("needs-person")]
        assert reopen.report_rows(rows) == ["#3", "#4"]
        # The comment is the mark of a finished report, so it is the last write.
        assert [call[1:] for call in fake.writes()] == [
            *(("reopen", "3"), ("comment", "3")),
            *(("reopen", "4"), ("comment", "4")),
        ]
        assert "it broke" in fake.bodies[0]

    def test_the_issues_come_from_github_and_not_from_the_row(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        assert reopen.report_failure(row("fail", 77)) == ["#3"]

    def test_a_merge_without_an_issue_gets_the_comment_itself(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch)
        assert reopen.report_failure(row("fail")) == ["#9"]
        assert fake.writes() == [("issue", "comment", "9")]

    @pytest.mark.parametrize(
        ("login", "places"), [("github-actions[bot]", []), ("somebody", ["#3"])]
    )
    def test_only_its_own_earlier_report_stops_a_second_one(
        self, monkeypatch: pytest.MonkeyPatch, login: str, places: list[str]
    ) -> None:
        earlier = comment(login, report.evidence_comment(row("fail")))
        self.answer(monkeypatch, 3, comments=[comment("x", ""), earlier])
        assert reopen.report_failure(row("fail")) == places

    @pytest.mark.parametrize(
        "change",
        [
            {"pr": "9"},
            {"merge": "main"},
            {"definitions_from": None},
            {"definitions_from": int("1" * 40)},
            {"checks": [{"id": 1}]},
        ],
    )
    def test_a_row_of_the_wrong_shape_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any]
    ) -> None:
        fake = self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="not usable"):
            reopen.report_failure(row("fail") | change)
        assert fake.calls == []

    def test_one_bad_row_does_not_stop_the_next_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="reported on #3; .*not usable"):
            reopen.report_rows([row("fail") | {"pr": None}, row("fail")])

    def test_text_that_no_file_can_hold_does_not_stop_the_next_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="reported on #3; .*surrogates"):
            reopen.report_rows([row("fail", evidence="\ud800"), row("fail")])

    def test_more_failed_rows_than_one_run_holds_write_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3)
        with pytest.raises(RecheckError, match="41 failed rows"):
            reopen.report_rows([row("fail")] * (reopen.MAX_REPORTS + 1))
        assert fake.calls == []

    @pytest.mark.parametrize(("days", "writes"), [(29, 2), (31, 0)])
    def test_an_old_merge_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, days: int, writes: int
    ) -> None:
        fake = self.answer(monkeypatch, 3, days=days)
        if writes:
            reopen.report_failure(row("fail"))
        else:
            with pytest.raises(RecheckError, match="more than 30 days ago"):
                reopen.report_failure(row("fail"))
        assert len(fake.writes()) == writes

    def test_the_comment_stays_under_the_limit_of_github(self) -> None:
        failed = row("fail", evidence="x" * 9000)
        failed["checks"] *= 100
        text = report.evidence_comment(failed)
        assert len(text) < 65_536
        assert "90 more failed checks are not shown." in text

    def test_a_deeply_nested_file_is_not_readable(self, tmp_path: Path) -> None:
        path = tmp_path / "rows.jsonl"
        path.write_text("[" * 200_000, encoding="utf-8")
        with pytest.raises(RecheckError, match="not readable"):
            reopen.read_rows(path)

    def test_a_row_that_names_another_commit_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = self.answer(monkeypatch, 3, commit="c" * 40)
        with pytest.raises(RecheckError, match="not as the row says"):
            reopen.report_failure(row("fail"))
        assert fake.calls == []

    def test_the_comment_shows_only_the_checks_that_failed(self) -> None:
        failed = row("fail")
        failed["checks"] += [{"id": "d", "condition": "x", "verdict": "pass", "evidence": "fine"}]
        assert "fine" not in report.evidence_comment(failed)

    def test_the_comment_holds_no_token_and_cannot_leave_its_block(self) -> None:
        token = "ghp_" + "a1B2" * 9
        text = report.evidence_comment(row("fail", 3, evidence=f"x {token}\n```\n@all"))
        assert token not in text
        assert text.count("```") == 2


class TestSummary:
    def test_the_rate_counts_only_judged_merges(self) -> None:
        out = ("uncovered", "pending", "needs-person", "broken-before", "error")
        rows = [row(item) for item in ("pass", "pass", "fail", "fixed-since", *out)]
        text = report.summary(rows)
        assert "2 of 4 passed. Merges read: 9." in text
        assert "4 s per merge, 0 model tokens" in text

    def test_a_result_for_a_person_comes_with_its_evidence(self) -> None:
        note = {"checks": [], "note": "gh did not answer"}
        text = report.summary([row("needs-person"), row("error") | note, row("pass")])
        questions = text.split("### Needs a look")[1]
        assert "c: it broke" in questions
        assert "gh did not answer" in questions
        assert "**#9** pass" not in questions
        assert "Needs a look" not in report.summary([row("pass")])

    def test_no_judged_merge_is_not_a_rate(self) -> None:
        assert "no merge got a verdict" in report.summary([row("uncovered")])
        assert "no merge got a verdict" in report.summary([])
