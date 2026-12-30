"""Final review: orphaned claims, the auth preflight, a missing git, and the eval-range rule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import pytest

from scripts.ci import merge_tree_materialization as mtm
from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_paths, loop_streak
from scripts.factory.loop_core import (
    EXIT_AUTH,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    LoopError,
)
from scripts.factory.loop_ledger import Claim, LedgerRead
from scripts.github_core import api
from scripts.github_core.api import GhAuthResult, GhAuthStatus
from tests.factory.factory_helpers import (
    FakeGitHub,
    check_equal,
    check_flag,
    check_in,
    claim_comment,
    git,
    pr_record,
    printed,
    record,
    write_record,
)
from tests.factory.paths_helpers import commit, feature, init_repo, run_check_paths, write

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_core import CycleRecord, Json, JsonObject

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
CADENCE = 60
ABORT_AFTER = 2
EXPIRED = 600
YOUNG = 30
Completed = mtm.subprocess.CompletedProcess[str]


def _obj(value: Json) -> JsonObject:
    return cast("JsonObject", value)


def _items(value: Json) -> list[JsonObject]:
    return cast("list[JsonObject]", value)


def _claim(position: int, minutes_ago: int) -> Claim:
    return Claim(NOW - timedelta(minutes=minutes_ago), position, 100 + position)


def _read(claims: list[Claim], posted: list[tuple[int, CycleRecord]]) -> LedgerRead:
    return LedgerRead(
        records=[rec for _, rec in posted],
        last_record_position=max((position for position, _ in posted), default=-1),
        claims=claims,
        unreadable=[],
        untrusted=[],
        record_positions=tuple(position for position, _ in posted),
    )


def _summary(read: LedgerRead) -> dict[str, Json]:
    orphans = loop_streak.orphaned_claims(read, NOW, CADENCE)
    return dict(loop_streak.summarize_ledger(read.records, ABORT_AFTER, orphans))


def test_two_orphaned_claims_abort() -> None:
    read = _read([_claim(0, EXPIRED + 200), _claim(1, EXPIRED)], [])
    state = _summary(read)
    check_equal([state["streak_without_pr"], state["abort"]], [2, True], "streak and abort")


def test_one_orphaned_claim_alone_does_not_abort() -> None:
    state = _summary(_read([_claim(0, EXPIRED)], []))
    check_equal([state["streak_without_pr"], state["abort"]], [1, False], "streak and abort")


def test_an_orphaned_claim_then_a_no_pr_record_aborts() -> None:
    read = _read([_claim(0, EXPIRED + 400), _claim(1, EXPIRED)], [(2, record(1, "no-pr"))])
    state = _summary(read)
    check_equal([state["streak_without_pr"], state["abort"]], [2, True], "streak and abort")


def test_a_no_pr_record_then_an_orphaned_claim_aborts() -> None:
    read = _read([_claim(1, EXPIRED)], [(0, record(1, "no-pr"))])
    state = _summary(read)
    check_equal([state["streak_without_pr"], state["abort"]], [2, True], "streak and abort")


def test_a_pr_record_after_an_orphan_resets_the_streak() -> None:
    read = _read([_claim(0, EXPIRED + 400), _claim(1, EXPIRED)], [(2, pr_record(1))])
    state = _summary(read)
    check_equal([state["streak_without_pr"], state["abort"]], [0, False], "streak and abort")


def test_a_record_after_the_claim_means_it_is_not_orphaned() -> None:
    read = _read([_claim(0, EXPIRED)], [(1, record(1, "no-pr"))])
    check_equal(loop_streak.orphaned_claims(read, NOW, CADENCE), [], "orphans")


def test_an_unexpired_claim_is_not_orphaned() -> None:
    read = _read([_claim(0, YOUNG)], [])
    check_equal(loop_streak.orphaned_claims(read, NOW, CADENCE), [], "orphans")


def test_two_claims_that_raced_for_one_cycle_share_its_record() -> None:
    read = _read([_claim(0, EXPIRED), _claim(1, EXPIRED - 1)], [(2, record(1, "no-pr"))])
    check_equal(loop_streak.orphaned_claims(read, NOW, CADENCE), [], "orphans")


def test_two_raced_claims_with_no_record_are_one_orphan() -> None:
    read = _read([_claim(0, EXPIRED), _claim(1, EXPIRED - 1)], [])
    orphans = loop_streak.orphaned_claims(read, NOW, CADENCE)
    check_equal([orphan.claim.position for orphan in orphans], [0], "orphans")


def test_a_second_claim_a_full_window_later_is_a_second_orphan() -> None:
    window_minutes = 2 * CADENCE
    read = _read([_claim(0, EXPIRED), _claim(1, EXPIRED - window_minutes)], [])
    orphans = loop_streak.orphaned_claims(read, NOW, CADENCE)
    check_equal([orphan.claim.position for orphan in orphans], [0, 1], "orphans")


def test_a_claim_just_inside_the_window_of_the_first_still_races_it() -> None:
    inside = 2 * CADENCE - 1
    read = _read([_claim(0, EXPIRED), _claim(1, EXPIRED - inside)], [])
    check_equal(len(loop_streak.orphaned_claims(read, NOW, CADENCE)), 1, "orphans")


def test_an_orphan_is_placed_after_the_record_that_came_before_it() -> None:
    read = _read(
        [_claim(1, EXPIRED + 400), _claim(2, EXPIRED)],
        [(0, record(1, "no-pr")), (3, record(2, "no-pr"))],
    )
    orphans = loop_streak.orphaned_claims(read, NOW, CADENCE)
    check_equal([orphan.after_cycle for orphan in orphans], [1], "after_cycle")


def _old(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def test_the_ledger_output_lists_the_orphaned_claims(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeGitHub(monkeypatch, [claim_comment(_old(10), 1), claim_comment(_old(5), 2)])
    check_equal(cli.main(["ledger"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_equal(_obj(out["orphaned_claims"])["count"], 2, "count")
    check_flag(out["abort"], "abort", expected=True)


def test_an_append_counts_the_claims_the_new_record_did_not_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    FakeGitHub(monkeypatch, [claim_comment(_old(10), 1), claim_comment(_old(5), 2)])
    path = write_record(tmp_path, record(1, "no-pr"))
    check_equal(cli.main(["ledger", "--append", str(path)]), EXIT_OK, "exit code")
    after = _obj(printed(capsys)["ledger"])
    check_equal([after["streak_without_pr"], after["abort"]], [2, True], "streak and abort")


@pytest.mark.parametrize(
    "argv",
    [["queue"], ["ledger"], ["claim"], ["scoreboard"], ["grade-state", "--pull-request", "1"]],
)
def test_invalid_credentials_exit_four_before_any_github_call(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def recorder(name: str) -> Callable[..., None]:
        def call(*_args: Json, **_kwargs: Json) -> None:
            calls.append(name)

        return call

    monkeypatch.setattr(github, "assert_gh_authenticated", api.assert_gh_authenticated)
    monkeypatch.setattr(
        api, "check_gh_auth", lambda: GhAuthResult(GhAuthStatus.INVALID_CREDENTIALS)
    )
    for name in (
        "resolve_repo_params",
        "fetch_issues",
        "fetch_comments",
        "create_issue_comment",
        "gh_api_paginated",
        "_run_gh",
    ):
        monkeypatch.setattr(github, name, recorder(name))
    check_equal(cli.main(argv), EXIT_AUTH, "exit code")
    check_equal(calls, [], "github calls")


def test_a_rate_limited_session_exits_three(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "assert_gh_authenticated", api.assert_gh_authenticated)
    monkeypatch.setattr(api, "check_gh_auth", lambda: GhAuthResult(GhAuthStatus.RATE_LIMITED))
    check_equal(cli.main(["queue"]), EXIT_EXTERNAL, "exit code")


def _launch_failure(_cwd: Path, *argv: str, **_kwargs: Json) -> Completed:
    return mtm.subprocess.CompletedProcess(
        list(argv), loop_paths.GIT_LAUNCH_FAILED_RC, "", "no git"
    )


def test_a_git_that_cannot_launch_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(loop_paths, "run_git", _launch_failure)
    with pytest.raises(LoopError, match="not installed or not on PATH") as excinfo:
        loop_paths.git(tmp_path, "status")
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_check_paths_exits_two_when_git_cannot_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop_paths, "run_git", _launch_failure)
    check_equal(cli.main(["check-paths", "--base=HEAD"]), EXIT_CONFIG, "exit code")


def test_a_git_failure_that_is_not_a_launch_failure_is_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(_cwd: Path, *argv: str, **_kwargs: Json) -> Completed:
        return mtm.subprocess.CompletedProcess(list(argv), 1, "", "bad")

    monkeypatch.setattr(loop_paths, "run_git", failing)
    check_equal(loop_paths.git(tmp_path, "status").returncode, 1, "return code")


def test_an_eval_commit_that_edits_an_existing_eval_is_an_offender(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "evals/old.yaml", "changed")
    base = commit(tmp_path, "edit an existing eval")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    offending = _items(out["offending"])
    check_equal(
        [(item["path"], item["pattern"]) for item in offending],
        [("evals/old.yaml", loop_paths.EXISTING_EVAL)],
        "offending",
    )


def test_an_eval_commit_that_deletes_an_existing_eval_is_an_offender(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    git(tmp_path, "rm", "-q", "evals/old.yaml")
    base = commit(tmp_path, "delete an eval")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    paths = [item["path"] for item in _items(out["offending"])]
    check_in("evals/old.yaml", paths, "offending paths")


def test_an_eval_commit_that_adds_a_new_eval_still_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "evals/new.yaml")
    base = commit(tmp_path, "add an eval")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    check_equal([code, out["offending"]], [EXIT_OK, []], "result")
