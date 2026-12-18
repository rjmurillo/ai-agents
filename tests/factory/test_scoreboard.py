"""scoreboard: counting, NOT MEASURED entries, operator input, and search paging."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_scoreboard
from scripts.factory.loop_core import (
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
)
from tests.factory.factory_helpers import (
    CONFIG,
    check_close,
    check_contains,
    check_equal,
    check_flag,
    check_true,
    printed,
)

if TYPE_CHECKING:
    from scripts.factory.loop_scoreboard import Pr

METRICS = CONFIG["scoreboard_metrics"]
TODAY = date(2026, 6, 15)
PAGE_SIZE = 100
TOTAL_ITEMS = 101
WINDOW_30 = 30
FACTORY_TITLE = "feat: a"
ATTRIBUTION = "text\n\n\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"
NOT_MEASURED_NAMES = (
    "cost_per_merged_pr_usd",
    "prs_per_1k_usd",
    "agent_hours_per_pr",
    "human_touchpoints_per_merged_pr",
    "scorer_weighted_pass_rate",
)


def pr(title: str, body: str | None) -> Pr:
    return cast("Pr", {"title": title, "body": body})


PRS = [
    pr(FACTORY_TITLE, ATTRIBUTION),
    pr("fix: b", "Co-authored-by: Claude <noreply@anthropic.com>"),
    pr('Revert "feat: a"', "plain"),
    pr("revert: c", None),
    pr("docs: d", "human written"),
]


def _value(entry: JsonObject) -> float | None:
    return cast("float | None", entry["value"])


def test_factory_share_and_revert_rate() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, METRICS)
    share = board["factory_share_of_merged_prs"]
    check_equal([share["numerator"], share["denominator"]], [2, 5], "share counts")
    check_close(_value(share), 0.4, "share value")
    check_equal(share["status"], "MEASURED", "share status")
    revert = board["revert_rate"]
    check_equal([revert["numerator"], revert["denominator"]], [2, 5], "revert counts")
    check_close(_value(revert), 0.4, "revert value")


def test_other_metrics_not_measured_with_reasons() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, METRICS)
    for name in NOT_MEASURED_NAMES:
        check_equal(board[name]["value"], None, f"{name} value")
        check_equal(board[name]["status"], "NOT MEASURED", f"{name} status")
        check_true(f"{name} has a reason", holds=bool(board[name]["reason"]))
    check_contains(str(board["human_touchpoints_per_merged_pr"]["reason"]), "owner account")
    check_contains(str(board["cost_per_merged_pr_usd"]["reason"]), "hub logs")


def test_unknown_metric_is_not_measured() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, ["brand_new_metric"])
    check_equal(board["brand_new_metric"]["status"], "NOT MEASURED", "status")


def test_operator_input_path() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, METRICS, cost_usd=50.0, agent_hours=10.0)
    check_equal(
        board["cost_per_merged_pr_usd"],
        {"value": 10.0, "status": "MEASURED", "source": "operator input"},
        "cost per PR",
    )
    check_close(_value(board["prs_per_1k_usd"]), 100.0, "PRs per 1k")
    check_close(_value(board["agent_hours_per_pr"]), 2.0, "hours per PR")
    check_equal(board["agent_hours_per_pr"]["source"], "operator input", "source")
    check_equal(board["scorer_weighted_pass_rate"]["status"], "NOT MEASURED", "scorer")


def test_only_given_operator_input_is_computed() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, METRICS, agent_hours=5.0)
    check_equal(board["agent_hours_per_pr"]["status"], "MEASURED", "hours")
    check_equal(board["cost_per_merged_pr_usd"]["status"], "NOT MEASURED", "cost")


def test_zero_cost_gives_no_prs_per_1k() -> None:
    board = loop_scoreboard.compute_scoreboard(PRS, METRICS, cost_usd=0.0)
    check_close(_value(board["cost_per_merged_pr_usd"]), 0.0, "cost per PR")
    check_equal(board["prs_per_1k_usd"]["status"], "NOT MEASURED", "PRs per 1k")


def test_no_merged_prs_is_not_measured_not_zero() -> None:
    board = loop_scoreboard.compute_scoreboard([], METRICS, cost_usd=5.0, agent_hours=1.0)
    for name in ("factory_share_of_merged_prs", "revert_rate"):
        check_equal(board[name]["value"], None, f"{name} value")
        check_equal(board[name]["status"], "NOT MEASURED", f"{name} status")
    check_equal(board["cost_per_merged_pr_usd"]["status"], "NOT MEASURED", "cost")


def _patch(
    monkeypatch: pytest.MonkeyPatch, prs: list[Pr], total: int, *, incomplete: bool = False
) -> list[date]:
    seen: list[date] = []

    def fetch(_owner: str, _repo: str, since: date) -> github.SearchResult:
        seen.append(since)
        return github.SearchResult(cast("list[JsonObject]", prs), total, incomplete)

    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(loop_scoreboard, "today", lambda: TODAY)
    monkeypatch.setattr(github, "fetch_merged_prs", fetch)
    return seen


def _metrics(out: JsonObject) -> dict[str, JsonObject]:
    return cast("dict[str, JsonObject]", out["metrics"])


def test_default_window_and_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _patch(monkeypatch, PRS, len(PRS))
    check_equal(cli.main(["scoreboard"]), EXIT_OK, "exit code")
    out = printed(capsys)
    window: JsonObject = {"start": "2026-06-08", "end": "2026-06-15", "days": 7}
    check_equal(out["window"], window, "window")
    check_equal(seen, [date(2026, 6, 8)], "since")
    check_equal(out["merged_prs"], 5, "merged_prs")
    check_flag(out["truncated"], "truncated", expected=False)
    check_flag(out["incomplete_results"], "incomplete_results", expected=False)
    check_equal(_metrics(out)["revert_rate"]["numerator"], 2, "revert numerator")


def test_days_override_cost_input_and_truncation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, 1200)
    code = cli.main(["scoreboard", "--days", "30", "--cost-usd", "25", "--agent-hours", "5"])
    out = printed(capsys)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(cast("JsonObject", out["window"])["days"], WINDOW_30, "days")
    check_flag(out["truncated"], "truncated", expected=True)
    check_close(_value(_metrics(out)["cost_per_merged_pr_usd"]), 5.0, "cost per PR")


def test_incomplete_search_results_mark_the_board_truncated(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, len(PRS), incomplete=True)
    check_equal(cli.main(["scoreboard"]), EXIT_OK, "exit code")
    out = printed(capsys)
    check_flag(out["truncated"], "truncated", expected=True)
    check_flag(out["incomplete_results"], "incomplete_results", expected=True)


@pytest.mark.parametrize("extra", [["--days", "0"], ["--cost-usd", "-1"], ["--agent-hours", "-2"]])
def test_invalid_inputs_exit_one(monkeypatch: pytest.MonkeyPatch, extra: list[str]) -> None:
    _patch(monkeypatch, PRS, len(PRS))
    check_equal(cli.main(["scoreboard", *extra]), EXIT_LOGIC, "exit code")


def test_both_invalid_inputs_are_reported_together(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, len(PRS))
    check_equal(cli.main(["scoreboard", "--days", "0", "--cost-usd", "-1"]), EXIT_LOGIC, "code")
    check_contains(str(printed(capsys)["error"]), "--cost-usd must not be negative", "--days")


def test_fetch_pages_until_short_page(monkeypatch: pytest.MonkeyPatch) -> None:
    pages: list[Json] = [
        {"total_count": TOTAL_ITEMS, "items": [{"title": str(i)} for i in range(PAGE_SIZE)]},
        {"total_count": TOTAL_ITEMS, "items": [{"title": "last"}]},
    ]
    calls: list[list[str]] = []

    def fake_call(args: list[str]) -> Json:
        calls.append(args)
        return pages[len(calls) - 1]

    monkeypatch.setattr(github, "gh_call", fake_call)
    found = github.fetch_merged_prs("o", "r", date(2026, 1, 1))
    check_equal(
        [len(found.items), found.total_count, len(calls)], [TOTAL_ITEMS, TOTAL_ITEMS, 2], "paging"
    )
    check_flag(found.incomplete, "incomplete", expected=False)
    check_contains(calls[0][1], "merged%3A%3E%3D2026-01-01", "is%3Apr")


def test_fetch_carries_the_incomplete_results_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    page: Json = {"total_count": 1, "incomplete_results": True, "items": [{"title": "x"}]}
    monkeypatch.setattr(github, "gh_call", lambda _args: page)
    check_flag(
        github.fetch_merged_prs("o", "r", date(2026, 1, 1)).incomplete, "incomplete", expected=True
    )


@pytest.mark.parametrize(
    "page", [[], {"items": []}, {"total_count": 1}, {"items": "x", "total_count": 1}]
)
def test_fetch_bad_shape_is_external_error(monkeypatch: pytest.MonkeyPatch, page: Json) -> None:
    monkeypatch.setattr(github, "gh_call", lambda _args: page)
    with pytest.raises(LoopError, match="unexpected shape") as excinfo:
        github.fetch_merged_prs("o", "r", date(2026, 1, 1))
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_a_truncated_search_marks_measured_metrics_partial(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, 1200)
    check_equal(cli.main(["scoreboard", "--cost-usd", "25"]), EXIT_OK, "exit code")
    metrics = _metrics(printed(capsys))
    share = metrics["factory_share_of_merged_prs"]
    check_equal(share["status"], "PARTIAL", "share status")
    check_equal([share["numerator"], share["denominator"]], [2, 5], "counts are kept")
    check_equal(metrics["revert_rate"]["status"], "PARTIAL", "revert status")
    check_equal(metrics["cost_per_merged_pr_usd"]["status"], "PARTIAL", "cost status")
    check_contains(str(share["reason"]), "truncated or incomplete")


def test_an_incomplete_search_marks_measured_metrics_partial(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, len(PRS), incomplete=True)
    check_equal(cli.main(["scoreboard"]), EXIT_OK, "exit code")
    check_equal(_metrics(printed(capsys))["revert_rate"]["status"], "PARTIAL", "revert status")


def test_partial_leaves_not_measured_entries_alone(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, 1200)
    check_equal(cli.main(["scoreboard"]), EXIT_OK, "exit code")
    entry = _metrics(printed(capsys))["scorer_weighted_pass_rate"]
    check_equal(entry["status"], "NOT MEASURED", "status")


def test_a_complete_search_stays_measured(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _patch(monkeypatch, PRS, len(PRS))
    check_equal(cli.main(["scoreboard"]), EXIT_OK, "exit code")
    check_equal(_metrics(printed(capsys))["revert_rate"]["status"], "MEASURED", "status")
