"""A blocked cycle counts as blocked only while GitHub reports an open blocker."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_blockers, loop_shipped, loop_streak
from scripts.factory import loop_github as github
from scripts.factory.loop_core import (
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    CycleRecord,
    Issue,
    Json,
    LoopError,
)
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_equal,
    check_flag,
    issue,
    record_with,
    write_record,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.github_core.api import RepoInfo

REPO = cast("RepoInfo", SimpleNamespace(owner="o", repo="r"))


def _rec(cycle: int, outcome: str, **fields: Json) -> CycleRecord:
    base = dict(record_with(cycle, outcome, []))
    base.update(fields)
    return cast("CycleRecord", base)


def _with_blockers(counts: dict[int, int]) -> Callable[[str, str, int], Issue]:
    def fetch(_owner: str, _repo: str, number: int) -> Issue:
        if number not in counts:
            raise LoopError(EXIT_EXTERNAL, "gh api failed")
        return issue(
            number, "body", issue_dependencies_summary=cast("Json", {"blocked_by": counts[number]})
        )

    return fetch


def test_a_closed_blocker_does_not_count_as_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({1: 0, 2: 1}))
    check_equal(loop_blockers.open_blocked_issues(REPO, [1, 2]), frozenset({2}), "open blocked")


def test_an_unreadable_issue_is_not_counted_as_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({}))
    check_equal(loop_blockers.open_blocked_issues(REPO, [7]), frozenset(), "open blocked")


def test_a_blocked_only_cycle_whose_blocker_closed_counts_toward_the_streak() -> None:
    records = [_rec(1, "no-pr"), _rec(2, "no-pr", worked=[], blocked=[8181]), _rec(3, "no-pr")]
    state = loop_streak.summarize_ledger(records, 3, open_blocked=[])
    check_equal([state["streak_without_pr"], state["abort"]], [3, True], "closed blocker counts")


def test_the_default_counts_a_blocked_only_cycle() -> None:
    only = _rec(2, "no-pr", worked=[], blocked=[8181])
    check_flag(loop_shipped.is_blocked_only(only), "blocked only without proof", expected=False)


def test_every_listed_finding_needs_an_open_blocker() -> None:
    only = _rec(2, "no-pr", worked=[], blocked=[8181, 8182])
    check_flag(loop_shipped.is_blocked_only(only, [8181]), "one open of two", expected=False)
    check_flag(loop_shipped.is_blocked_only(only, [8181, 8182]), "both open", expected=True)


def test_blocked_candidates_stop_at_the_newest_pr() -> None:
    records = [
        _rec(1, "no-pr", worked=[], blocked=[1]),
        _rec(2, "pr"),
        _rec(3, "no-pr", worked=[], blocked=[3]),
        _rec(4, "no-pr", worked=[5], blocked=[4]),
        _rec(5, "no-pr", worked=[], blocked=[3, 5]),
    ]
    check_equal(loop_streak.blocked_candidates(records), [3, 5], "candidates")


def test_a_record_may_list_only_findings_with_an_open_blocker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({1: 1, 2: 0}))
    loop_blockers.check_blocked(REPO, _rec(2, "no-pr", worked=[], blocked=[1]))
    with pytest.raises(LoopError) as caught:
        loop_blockers.check_blocked(REPO, _rec(2, "no-pr", worked=[], blocked=[1, 2]))
    check_equal(caught.value.code, EXIT_LOGIC, "exit code")


def test_a_record_without_blocked_needs_no_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({}))
    loop_blockers.check_blocked(REPO, _rec(2, "no-pr", worked=[]))


def _append_blocked(tmp_path: Path, blocked: list[int]) -> int:
    rec = _rec(1, "no-pr", worked=[], blocked=cast("Json", blocked))
    return cli.main(["ledger", "--append", str(write_record(tmp_path, rec))])


def test_the_append_refuses_a_blocked_finding_with_no_open_blocker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = FakeGitHub(monkeypatch, [])
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({8181: 0}))
    check_equal(_append_blocked(tmp_path, [8181]), EXIT_LOGIC, "exit code")
    check_equal(fake.posted, [], "posted")


def test_the_append_posts_a_blocked_finding_with_an_open_blocker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = FakeGitHub(monkeypatch, [])
    monkeypatch.setattr(github, "fetch_issue", _with_blockers({8181: 1}))
    check_equal(_append_blocked(tmp_path, [8181]), EXIT_OK, "exit code")
    check_equal(len(fake.posted), 1, "posted")
