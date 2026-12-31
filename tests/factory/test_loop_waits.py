"""An expired claim whose own PR waited for a grade ruling stays out of the abort streak."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_core import EXIT_EXTERNAL, EXIT_OK, LoopError
from scripts.factory.loop_grade import DISPUTE, RULING
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_equal,
    claim_comment,
    issue,
    printed,
    record_with,
    write_record,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_core import Comment, Issue, Json, JsonObject

CLAIMED = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
WINDOW = timedelta(hours=8)
SECOND = timedelta(seconds=1)
INSIDE, EXPIRED = CLAIMED + timedelta(hours=2), CLAIMED + WINDOW
AGAIN = EXPIRED + timedelta(hours=1)
NOW = AGAIN + timedelta(hours=2)
LEDGER, PULL = 7, 41


def _note(number: int, mark: str, data: JsonObject, at: datetime, **fields: str) -> Comment:
    row = {
        "id": number,
        "body": f"{mark}\n```json\n{json.dumps(data)}\n```",
        "author_association": "OWNER",
        "created_at": at.isoformat(),
        "updated_at": at.isoformat(),
        **fields,
    }
    return cast("Comment", row)


def _dispute(at: datetime = INSIDE, number: int = 1, **fields: str) -> Comment:
    return _note(number, DISPUTE, {"worker": "loop", "files": {"t.py": "d"}}, at, **fields)


def _ruling(
    verdict: str, at: datetime, dispute: int = 1, number: int = 2, reviewer: str = "june"
) -> Comment:
    data: JsonObject = {"dispute": dispute, "verdict": verdict, "reviewer": reviewer}
    return _note(number, RULING, data, at)


def _pull(**fields: Json) -> Issue:
    shown: dict[str, Json] = {"pull_request": {}, "updated_at": NOW.isoformat(), **fields}
    return issue(PULL, "", CLAIMED.isoformat(), **shown)


def _claims(*times: datetime) -> list[Comment]:
    return [claim_comment(at.isoformat(), 50 + index) for index, at in enumerate(times)]


@pytest.fixture
def ledger(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., tuple[Json, Json]]:
    """Give a reader of the streak and the abort flag, for claims and one PR.

    Returns:
        The reader. More arguments go to the ``ledger`` command.
    """

    def read(
        claims: list[Comment], notes: list[Comment], *more: str, pull: Issue | None = None
    ) -> tuple[Json, Json]:
        fake = FakeGitHub(monkeypatch, claims)
        fake.issues.append(pull or _pull())
        threads = {LEDGER: fake.comments, PULL: notes}
        monkeypatch.setattr(github, "fetch_comments", lambda _o, _r, number: threads[number])
        monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)
        check_equal(cli.main(["ledger", *more]), EXIT_OK, "exit code")
        out = printed(capsys)
        state = cast("JsonObject", out["ledger"]) if more else out
        return state["streak_without_pr"], state["abort"]

    return read


@pytest.mark.parametrize(
    ("notes", "streak"),
    [
        pytest.param([], 1, id="no dispute"),
        pytest.param([_dispute()], 0, id="open dispute"),
        pytest.param([_dispute(CLAIMED)], 0, id="dispute at the start"),
        pytest.param([_dispute(CLAIMED - SECOND)], 1, id="dispute before the claim"),
        pytest.param([_dispute(EXPIRED - SECOND)], 0, id="dispute just before the expiry"),
        pytest.param([_dispute(EXPIRED)], 1, id="dispute at the expiry"),
        pytest.param([_dispute(author_association="NONE")], 1, id="dispute from outside"),
        pytest.param([_dispute(updated_at=NOW.isoformat())], 1, id="edited dispute"),
        pytest.param([_dispute(), _ruling("accept", EXPIRED - SECOND)], 1, id="accepted in time"),
        pytest.param([_dispute(), _ruling("reject", EXPIRED - SECOND)], 1, id="refused in time"),
        pytest.param([_dispute(), _ruling("reject", EXPIRED)], 0, id="refused at the expiry"),
        pytest.param([_dispute(), _ruling("maybe", INSIDE)], 0, id="unknown verdict"),
        pytest.param(
            [_dispute(), _ruling("accept", INSIDE, reviewer="loop")], 0, id="own acceptance"
        ),
        pytest.param(
            [_dispute(), _ruling("reject", INSIDE), _dispute(INSIDE, 3)], 0, id="second dispute"
        ),
        pytest.param(
            [_dispute(), _dispute(INSIDE, 3), _ruling("accept", INSIDE, dispute=3, number=4)],
            1,
            id="only the replaced dispute is open",
        ),
    ],
)
def test_only_an_open_dispute_from_the_window_leaves_the_claim_out(
    ledger: Callable[..., tuple[Json, Json]], notes: list[Comment], streak: int
) -> None:
    check_equal(ledger(_claims(CLAIMED), notes), (streak, False), "streak and abort")


@pytest.mark.parametrize(
    "pull",
    [
        pytest.param(_pull(author_association="NONE"), id="author from outside"),
        pytest.param(_pull(created_at=EXPIRED.isoformat()), id="opened after the window"),
        pytest.param(_pull(updated_at=(CLAIMED - SECOND).isoformat()), id="not touched since"),
        pytest.param(issue(PULL, "", updated_at=NOW.isoformat()), id="an issue"),
    ],
)
def test_only_a_trusted_pull_request_of_the_loop_counts(
    ledger: Callable[..., tuple[Json, Json]], pull: Issue
) -> None:
    state = ledger(_claims(CLAIMED), [_dispute()], pull=pull)
    check_equal(state, (1, False), "streak and abort")


@pytest.mark.parametrize(("notes", "streak"), [([_dispute()], 0), ([], 1)])
def test_two_claims_that_raced_stay_one_group(
    ledger: Callable[..., tuple[Json, Json]], notes: list[Comment], streak: int
) -> None:
    raced = _claims(CLAIMED, CLAIMED + timedelta(minutes=5))
    check_equal(ledger(raced, notes), (streak, False), "streak and abort")


def test_two_disputes_leave_out_two_claims_and_no_third(
    ledger: Callable[..., tuple[Json, Json]],
) -> None:
    first, second = CLAIMED - 2 * WINDOW, CLAIMED - WINDOW
    notes = [
        _dispute(first + SECOND),
        _ruling("reject", second),
        _dispute(second + SECOND, 3),
        _ruling("accept", CLAIMED, dispute=3, number=4),
    ]
    pull = _pull(created_at=first.isoformat())
    state = ledger(_claims(first, second, CLAIMED), notes, pull=pull)
    check_equal(state, (1, False), "streak and abort")


@pytest.mark.parametrize(
    ("notes", "expected"),
    [
        pytest.param([_dispute(), _ruling("reject", AGAIN)], (1, False), id="waited"),
        pytest.param([], (2, True), id="stalled"),
    ],
)
def test_a_refusal_after_a_long_wait_counts_once(
    ledger: Callable[..., tuple[Json, Json]],
    tmp_path: Path,
    notes: list[Comment],
    expected: tuple[int, bool],
) -> None:
    path = write_record(tmp_path, record_with(1, "no-pr", []))
    claims = _claims(CLAIMED, AGAIN)
    state = ledger(claims, notes, "--append", str(path), "--claim-at", AGAIN.isoformat())
    check_equal(state, expected, "after the append")
    check_equal(ledger(claims, notes), expected, "in the next read")


def _no_answer(*_args: str | int) -> Json:
    raise LoopError(EXIT_EXTERNAL, "no answer")


@pytest.mark.parametrize("call", ["fetch_issues", "fetch_comments"])
def test_a_failed_read_stops_the_command(monkeypatch: pytest.MonkeyPatch, call: str) -> None:
    fake = FakeGitHub(monkeypatch, _claims(CLAIMED))
    fake.issues.append(_pull())
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)
    answers = iter((getattr(github, call), _no_answer))

    def answer(*args: str | int) -> Json:
        reply = next(answers)
        return cast("Json", reply(*args))

    monkeypatch.setattr(github, call, answer)
    check_equal(cli.main(["ledger"]), EXIT_EXTERNAL, "exit code")


def test_a_ledger_with_no_expired_claim_reads_no_pull_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeGitHub(monkeypatch, _claims(NOW - timedelta(hours=1)))
    fake.issues.append(_pull())
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: NOW)
    threads = {LEDGER: fake.comments}
    monkeypatch.setattr(github, "fetch_comments", lambda _o, _r, number: threads[number])
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
