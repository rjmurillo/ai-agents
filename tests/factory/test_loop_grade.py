"""A loop PR that waits for a grade ruling: its state, and what the wait costs."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop, loop_grade, loop_ledger, loop_streak
from scripts.factory import loop_github as github
from scripts.factory.loop_core import EXIT_EXTERNAL, LoopError
from scripts.github_core.api import RepoInfo
from scripts.grading import rulings
from tests.factory.factory_helpers import (
    CYCLE_MARKER,
    check_contains,
    check_equal,
    check_flag,
    claim_comment,
    comment,
    cycle_comment,
    printed,
    record_with,
)

if TYPE_CHECKING:
    from scripts.factory.loop_core import Comment, Json, JsonObject
    from scripts.factory.loop_grade import CheckRun, Row

EARLY, GRADED, RULED, LATER = (f"2026-12-30T{hour}:00:00Z" for hour in ("09", "10", "11", "12"))
PULL = 41
HEAD = "a" * 40


def _row(number: int, mark: str, data: JsonObject, *, at: str = RULED, edited: str = "") -> Row:
    return {
        "id": number,
        "body": f"{mark}\n```json\n{json.dumps(data)}\n```",
        "author_association": "OWNER",
        "created_at": at,
        "updated_at": edited or at,
    }


_FILES: JsonObject = {"tests/test_a.py": "d1"}


def _dispute(number: int = 1) -> Row:
    data: JsonObject = {"worker": "loop", "files": _FILES, "reason": "r"}
    return _row(number, loop_grade.DISPUTE, data)


def _ruling(verdict: str, dispute: int = 1, number: int = 2, **more: str) -> Row:
    return _row(
        number,
        loop_grade.RULING,
        {"dispute": dispute, "verdict": verdict, "reviewer": "june", **more},
    )


def _check(name: str, conclusion: str | None, started_at: str = GRADED) -> CheckRun:
    status = "completed" if conclusion else "in_progress"
    return {"name": name, "status": status, "conclusion": conclusion, "started_at": started_at}


def _state(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    checks: list[CheckRun],
    rows: list[Row],
) -> dict[str, Json]:
    def reply(args: list[str]) -> Json:
        if "check-runs" in args[1]:
            return cast("Json", {"total_count": len(checks), "check_runs": checks})
        return {"head": {"sha": HEAD}}

    monkeypatch.setattr(github, "resolve_repo_params", lambda: RepoInfo("o", "r"))
    monkeypatch.setattr(github, "gh_call", reply)
    monkeypatch.setattr(github, "fetch_comments", lambda *_: rows)
    code = improvement_loop.main(["grade-state", "--pull-request", str(PULL)])
    check_equal(code, 0, "exit code")
    return printed(capsys)


RED = _check(loop_grade.GRADE_JOB, "failure")


@pytest.mark.parametrize(
    ("checks", "rows", "expected"),
    [
        pytest.param([], [], "none", id="the PR touched no test"),
        pytest.param([_check(loop_grade.GRADE_JOB, "success")], [], "none", id="green"),
        pytest.param([_check(loop_grade.GRADE_JOB, "skipped")], [], "none", id="skipped"),
        pytest.param([_check(loop_grade.GRADE_JOB, None)], [], "running", id="running"),
        pytest.param(
            [{**RED, "status": "queued", "conclusion": None, "started_at": None}, RED],
            [_dispute(), _ruling("accept")],
            "running",
            id="a queued run is newer than a red one",
        ),
        pytest.param(
            [{**RED, "started_at": None}, _check(loop_grade.GRADE_JOB, "success")],
            [],
            "none",
            id="a finished run without a start time is not the newest",
        ),
        pytest.param([RED], [], "undisputed", id="red with no dispute, also a real failure"),
        pytest.param([RED], [_dispute()], "waiting", id="the PR waits"),
        pytest.param([RED], [_dispute(), _ruling("accept")], "accepted", id="the ruling came"),
        pytest.param([RED], [_dispute(), _ruling("reject")], "refused", id="the ruling refuses"),
        pytest.param(
            [_check(loop_grade.GRADE_JOB, "failure", LATER)],
            [_dispute(), _ruling("accept")],
            "undisputed",
            id="the ruling was for an old head",
        ),
        pytest.param(
            [_check(loop_grade.GRADE_JOB, "failure", RULED)],
            [_dispute(), _ruling("reject")],
            "refused",
            id="a grade from the same second asks for no second dispute",
        ),
        pytest.param(
            [_check(loop_grade.GRADE_JOB, "failure", LATER)],
            [_dispute(), _ruling("reject")],
            "undisputed",
            id="red again after a refusal, also when the job itself failed",
        ),
        pytest.param(
            [RED], [_dispute(), _ruling("maybe")], "waiting", id="an unknown verdict rules nothing"
        ),
        pytest.param(
            [RED],
            [_dispute(), _row(2, loop_grade.RULING, {"dispute": 1, "verdict": ["accept"]})],
            "waiting",
            id="a list is no verdict",
        ),
        pytest.param(
            [RED],
            [_dispute(), _row(2, loop_grade.RULING, {"dispute": 1, "verdict": {}})],
            "waiting",
            id="an object is no verdict",
        ),
        pytest.param(
            [RED],
            [_dispute(), _ruling("reject"), _dispute(3)],
            "waiting",
            id="a second dispute waits, and the old ruling is not for it",
        ),
        pytest.param(
            [RED],
            [_dispute(), _ruling("accept", reviewer="loop")],
            "waiting",
            id="the worker cannot rule on its own dispute",
        ),
        pytest.param(
            [RED],
            [
                _dispute(),
                _row(2, loop_grade.RULING, {"dispute": 1, "verdict": "accept"}, edited=LATER),
            ],
            "waiting",
            id="an edited ruling does not count",
        ),
        pytest.param(
            [RED, _check(loop_grade.GRADE_JOB, "success", LATER)],
            [_dispute(), _ruling("accept")],
            "none",
            id="the newest run of the job counts",
        ),
    ],
)
def test_the_state_names_what_the_pull_request_needs(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    checks: list[CheckRun],
    rows: list[Row],
    expected: str,
) -> None:
    report = _state(capsys, monkeypatch, checks, rows)
    check_equal([report["state"], report["head"]], [expected, HEAD], "state and head")


def test_the_report_names_the_comments_and_the_other_red_checks(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = [RED, _check(loop_grade.SUMMARY_JOB, "failure"), _check("Validate PR", "failure")]
    report = _state(capsys, monkeypatch, checks, [_dispute(), _ruling("reject")])
    check_equal(report["other_red"], ["Validate PR"], "other red checks")
    check_equal([report["dispute"], report["ruling"]], [1, 2], "comments")
    check_equal(report["files"], _FILES, "disputed files")
    check_equal(report["disputes_without_acceptance"], 1, "used disputes")


def test_a_red_summary_with_a_green_grade_is_a_normal_red_check(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = [
        _check(loop_grade.GRADE_JOB, "success"),
        _check(loop_grade.SUMMARY_JOB, "failure"),
    ]
    report = _state(capsys, monkeypatch, checks, [])
    check_equal([report["state"], report["other_red"]], ["none", [loop_grade.SUMMARY_JOB]])


def test_every_page_of_the_check_runs_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    pages: list[Json] = [
        cast("Json", {"total_count": 2, "check_runs": [_check(name, "success")]}) for name in "ab"
    ]
    monkeypatch.setattr(github, "gh_call", lambda _args: pages.pop(0))
    check_equal([run["name"] for run in loop_grade.fetch_check_runs("o", "r", HEAD)], ["a", "b"])


@pytest.mark.parametrize("page", [[], {}, {"total_count": 1, "check_runs": []}])
def test_an_incomplete_answer_is_an_error(monkeypatch: pytest.MonkeyPatch, page: Json) -> None:
    monkeypatch.setattr(github, "gh_call", lambda _args: page)
    with pytest.raises(LoopError) as caught:
        loop_grade.fetch_check_runs("o", "r", HEAD)
    check_equal(caught.value.code, EXIT_EXTERNAL, "exit code")


def test_a_pull_request_with_no_head_is_an_error(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(github, "resolve_repo_params", lambda: RepoInfo("o", "r"))
    monkeypatch.setattr(github, "gh_call", lambda _args: {})
    code = improvement_loop.main(["grade-state", "--pull-request", str(PULL)])
    check_equal(code, EXIT_EXTERNAL, "exit code")
    check_contains(capsys.readouterr().err, "no head")


def test_the_markers_are_the_ones_of_the_grader() -> None:
    check_equal(
        [loop_grade.DISPUTE, loop_grade.RULING, loop_grade.MEMBERS],
        [rulings.DISPUTE, rulings.RULING, rulings.MEMBERS],
        "markers",
    )


def _outside(row: Row) -> Row:
    return {**row, "author_association": "CONTRIBUTOR"}


def _text(row: Row, body: str | None) -> Row:
    return {**row, "body": body}


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [_ruling("accept")],
        [_dispute()],
        [_dispute(), _ruling("accept")],
        [_dispute(), _ruling("reject")],
        [_dispute(), _ruling("maybe")],
        [_dispute(), _ruling("accept", dispute=9)],
        [_dispute(), _ruling("accept", reviewer=" LOOP ")],
        [_dispute(), _ruling("accept", reviewer=" ")],
        [_dispute(), _ruling("accept"), _ruling("reject", number=3)],
        [_dispute(), _ruling("reject"), _ruling("accept", number=3)],
        [_dispute(), _outside(_ruling("accept"))],
        [_dispute(), _text(_ruling("accept"), None)],
        [_dispute(), _text(_ruling("accept"), f"{loop_grade.RULING}\n```json\n{{\n```")],
        [_dispute(), _text(_ruling("accept"), f"{loop_grade.RULING}\n```json\n[]\n```")],
        [_dispute(), _text(_ruling("accept"), f"no marker\n```json\n{'9' * 5000}\n```")],
        [_dispute(4), _ruling("accept", dispute=4)],
        [_dispute(), _ruling("reject"), _dispute(3), _ruling("accept", dispute=3, number=4)],
    ],
)
def test_the_loop_and_the_grader_agree_on_each_dispute(rows: list[Row]) -> None:
    notes = loop_grade.read_notes(rows)
    comments = rulings.read_comments(rows)
    check_equal(
        [(note.number, note.kind, note.data) for note in notes],
        [(item.number, item.kind, item.data) for item in comments],
        "comments",
    )
    check_equal(
        [
            loop_grade.answer_to(note, notes).accepted
            for note in notes
            if note.kind == loop_grade.DISPUTE
        ],
        [rulings.accepted_by(item, comments) for item in comments if item.kind == rulings.DISPUTE],
        "accepted disputes",
    )


# What the wait costs in the abort streak. The loop posts no record while a PR waits.
CLAIMED = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
CADENCE = 240
WINDOW = timedelta(minutes=CADENCE * loop_streak.CLAIM_WINDOW_FACTOR)
ABORT_AFTER = 2


def _ledger(now: datetime, *comments: Comment) -> tuple[int, bool]:
    read = loop_ledger.read_ledger(comments, CYCLE_MARKER)
    orphans = loop_streak.orphaned_claims(read, now, CADENCE)
    state = loop_streak.summarize_ledger(read.records, ABORT_AFTER, orphans)
    return cast("int", state["streak_without_pr"]), bool(state["abort"])


def test_a_wait_inside_the_claim_window_costs_nothing_yet_and_one_count_after_it() -> None:
    claim = claim_comment(CLAIMED.isoformat())
    check_equal(_ledger(CLAIMED + WINDOW - timedelta(minutes=1), claim), (0, False), "inside")
    check_equal(_ledger(CLAIMED + WINDOW + timedelta(minutes=1), claim), (1, False), "after")


def test_a_live_check_under_a_new_claim_keeps_the_count_of_the_waiting_pull_request() -> None:
    again = CLAIMED + WINDOW + timedelta(minutes=5)
    live = record_with(1, "no-pr", [])
    live["worked"] = []
    live["live_checked"] = [
        {"friction_key": "k", "pr": "https://example.test/pr/9", "post_count": 0, "moved": True}
    ]
    state = _ledger(
        again + timedelta(hours=1),
        claim_comment(CLAIMED.isoformat(), 50),
        claim_comment(again.isoformat(), 51),
        cycle_comment(live, 52),
    )
    check_equal(state, (1, False), "streak and abort")


def test_a_merge_after_the_wait_ends_the_streak() -> None:
    again = CLAIMED + WINDOW + timedelta(minutes=5)
    state = _ledger(
        again + timedelta(hours=1),
        claim_comment(CLAIMED.isoformat(), 50),
        claim_comment(again.isoformat(), 51),
        cycle_comment(record_with(1, "pr", ["https://example.test/pr/1"]), 52),
    )
    check_equal(state, (0, False), "streak and abort")


def test_an_abort_stays_true_for_a_run_that_only_finds_a_waiting_pull_request() -> None:
    first = CLAIMED - 2 * WINDOW
    claims = [claim_comment(first.isoformat(), 49), claim_comment(CLAIMED.isoformat(), 50)]
    streak, abort = _ledger(CLAIMED + WINDOW + timedelta(minutes=1), *claims)
    check_equal(streak, ABORT_AFTER, "streak")
    check_flag(abort, "abort", expected=True)


def test_a_comment_that_is_no_record_does_not_answer_the_claim() -> None:
    note = comment("The PR waits for a grade ruling.", "OWNER", 60)
    state = _ledger(
        CLAIMED + WINDOW + timedelta(minutes=1), claim_comment(CLAIMED.isoformat()), note
    )
    check_equal(state, (1, False), "streak and abort")
