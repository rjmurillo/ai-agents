"""scoreboard: counting, NOT MEASURED entries, operator input, and search paging."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_scoreboard
from scripts.factory.loop_core import EXIT_EXTERNAL, EXIT_LOGIC, EXIT_OK, LoopError
from tests.factory.factory_helpers import CONFIG

METRICS = CONFIG["scoreboard_metrics"]
TODAY = date(2026, 6, 15)


def pr(title: str, body: str | None) -> dict[str, Any]:
    return {"title": title, "body": body}


PRS = [
    pr(
        "feat: a", "text\n\n\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"
    ),
    pr("fix: b", "Co-authored-by: Claude <noreply@anthropic.com>"),
    pr('Revert "feat: a"', "plain"),
    pr("revert: c", None),
    pr("docs: d", "human written"),
]


class TestCompute:
    def test_factory_share_and_revert_rate(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, METRICS)
        share = board["factory_share_of_merged_prs"]
        assert (share["numerator"], share["denominator"], share["value"]) == (2, 5, 0.4)
        assert share["status"] == "MEASURED"
        revert = board["revert_rate"]
        assert (revert["numerator"], revert["denominator"], revert["value"]) == (2, 5, 0.4)

    def test_other_metrics_not_measured_with_reasons(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, METRICS)
        for name in (
            "cost_per_merged_pr_usd",
            "prs_per_1k_usd",
            "agent_hours_per_pr",
            "human_touchpoints_per_merged_pr",
            "scorer_weighted_pass_rate",
        ):
            assert board[name]["value"] is None
            assert board[name]["status"] == "NOT MEASURED"
            assert board[name]["reason"]
        assert "owner account" in board["human_touchpoints_per_merged_pr"]["reason"]
        assert "hub logs" in board["cost_per_merged_pr_usd"]["reason"]

    def test_unknown_metric_is_not_measured(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, ["brand_new_metric"])
        assert board["brand_new_metric"]["status"] == "NOT MEASURED"

    def test_operator_input_path(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, METRICS, cost_usd=50.0, agent_hours=10.0)
        assert board["cost_per_merged_pr_usd"] == {
            "value": 10.0,
            "status": "MEASURED",
            "source": "operator input",
        }
        assert board["prs_per_1k_usd"]["value"] == 100.0
        assert board["agent_hours_per_pr"]["value"] == 2.0
        assert board["agent_hours_per_pr"]["source"] == "operator input"
        assert board["scorer_weighted_pass_rate"]["status"] == "NOT MEASURED"

    def test_only_given_operator_input_is_computed(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, METRICS, agent_hours=5.0)
        assert board["agent_hours_per_pr"]["status"] == "MEASURED"
        assert board["cost_per_merged_pr_usd"]["status"] == "NOT MEASURED"

    def test_zero_cost_gives_no_prs_per_1k(self) -> None:
        board = loop_scoreboard.compute_scoreboard(PRS, METRICS, cost_usd=0.0)
        assert board["cost_per_merged_pr_usd"]["value"] == 0.0
        assert board["prs_per_1k_usd"]["status"] == "NOT MEASURED"

    def test_no_merged_prs_is_not_measured_not_zero(self) -> None:
        board = loop_scoreboard.compute_scoreboard([], METRICS, cost_usd=5.0, agent_hours=1.0)
        for name in ("factory_share_of_merged_prs", "revert_rate"):
            assert board[name]["value"] is None
            assert board[name]["status"] == "NOT MEASURED"
        assert board["cost_per_merged_pr_usd"]["status"] == "NOT MEASURED"


class TestCommand:
    def _patch(
        self,
        monkeypatch: pytest.MonkeyPatch,
        prs: list[dict[str, Any]],
        total: int,
        incomplete: bool = False,
    ) -> list[date]:
        seen: list[date] = []
        monkeypatch.setattr(
            github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r")
        )
        monkeypatch.setattr(loop_scoreboard, "today", lambda: TODAY)

        def fetch(owner: str, repo: str, since: date) -> github.SearchResult:
            seen.append(since)
            return github.SearchResult(prs, total, incomplete)

        monkeypatch.setattr(github, "fetch_merged_prs", fetch)
        return seen

    def test_default_window_and_output(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        seen = self._patch(monkeypatch, PRS, len(PRS))
        assert cli.main(["scoreboard"]) == EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["window"] == {"start": "2026-06-08", "end": "2026-06-15", "days": 7}
        assert seen == [date(2026, 6, 8)]
        assert out["merged_prs"] == 5
        assert out["truncated"] is False
        assert out["incomplete_results"] is False
        assert out["metrics"]["revert_rate"]["numerator"] == 2

    def test_days_override_cost_input_and_truncation(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._patch(monkeypatch, PRS, 1200)
        code = cli.main(["scoreboard", "--days", "30", "--cost-usd", "25", "--agent-hours", "5"])
        out = json.loads(capsys.readouterr().out)
        assert code == EXIT_OK
        assert out["window"]["days"] == 30
        assert out["truncated"] is True
        assert out["metrics"]["cost_per_merged_pr_usd"]["value"] == 5.0

    def test_incomplete_search_results_mark_the_board_truncated(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._patch(monkeypatch, PRS, len(PRS), incomplete=True)
        assert cli.main(["scoreboard"]) == EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert out["truncated"] is True
        assert out["incomplete_results"] is True

    @pytest.mark.parametrize(
        "extra", [["--days", "0"], ["--cost-usd", "-1"], ["--agent-hours", "-2"]]
    )
    def test_invalid_inputs_exit_one(
        self, monkeypatch: pytest.MonkeyPatch, extra: list[str]
    ) -> None:
        self._patch(monkeypatch, PRS, len(PRS))
        assert cli.main(["scoreboard", *extra]) == EXIT_LOGIC


class TestFetchMergedPrs:
    def test_pages_until_short_page(self, monkeypatch: pytest.MonkeyPatch) -> None:
        pages = [
            {"total_count": 101, "items": [{"title": str(i)} for i in range(100)]},
            {"total_count": 101, "items": [{"title": "last"}]},
        ]
        calls: list[list[str]] = []

        def fake_call(args: list[str]) -> object:
            calls.append(args)
            return pages[len(calls) - 1]

        monkeypatch.setattr(github, "gh_call", fake_call)
        found = github.fetch_merged_prs("o", "r", date(2026, 1, 1))
        assert (len(found.items), found.total_count, len(calls)) == (101, 101, 2)
        assert found.incomplete is False
        assert "merged%3A%3E%3D2026-01-01" in calls[0][1]
        assert "is%3Apr" in calls[0][1]

    def test_incomplete_results_flag_is_carried(self, monkeypatch: pytest.MonkeyPatch) -> None:
        page = {"total_count": 1, "incomplete_results": True, "items": [{"title": "x"}]}
        monkeypatch.setattr(github, "gh_call", lambda args: page)
        assert github.fetch_merged_prs("o", "r", date(2026, 1, 1)).incomplete is True

    def test_bad_shape_is_external_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(github, "gh_call", lambda args: [])
        with pytest.raises(LoopError) as excinfo:
            github.fetch_merged_prs("o", "r", date(2026, 1, 1))
        assert excinfo.value.code == EXIT_EXTERNAL
