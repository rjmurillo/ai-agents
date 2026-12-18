"""Queue parsing, hardening, classification, and ranking."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory import loop_queue
from scripts.factory.loop_core import EXIT_OK
from tests.factory.factory_helpers import (
    ATTEMPT_MARKER,
    CONFIG,
    fenced,
    issue,
)


def _body(raw_json: str) -> str:
    return f"```friction-finding\n{raw_json}\n```\n"


class TestParse:
    def test_fenced_block(self) -> None:
        finding = loop_queue.parse_finding(fenced())
        assert finding.source == "fenced"
        assert finding.friction_class == "flaky-ci"
        assert finding.failed_runs == 12
        assert finding.cost == {
            "tokens": 100000.0,
            "wall_minutes": 5.0,
            "retries": 3.0,
            "blocked_hours": 0.5,
        }
        assert finding.evidence == ["run 1", "run 2"]
        assert finding.suspected_root_cause == "cache miss"
        assert finding.problems == []

    def test_fenced_wins_over_prose(self) -> None:
        body = fenced(failed_runs=11) + "\nFailed runs: 99\n"
        assert loop_queue.parse_finding(body).failed_runs == 11

    def test_broken_fenced_json_falls_back_to_prose(self) -> None:
        body = "```friction-finding\n{not json\n```\nFailed runs: 14\nRetries: 2"
        finding = loop_queue.parse_finding(body)
        assert finding.source == "prose"
        assert finding.failed_runs == 14

    def test_prose_fallback(self) -> None:
        body = (
            "Friction class: slow-tests\n"
            "Failed runs: 1,250\n"
            "Tokens: 2,500,000\n"
            "Retries: 4\n"
            "Wall time minutes: 12.5\n"
            "Blocked hours: 1.5\n"
        )
        finding = loop_queue.parse_finding(body)
        assert finding.source == "prose"
        assert finding.friction_class == "slow-tests"
        assert finding.failed_runs == 1250
        assert finding.cost == {
            "tokens": 2500000.0,
            "retries": 4.0,
            "wall_minutes": 12.5,
            "blocked_hours": 1.5,
        }

    def test_prose_is_case_insensitive_and_tolerates_bold(self) -> None:
        finding = loop_queue.parse_finding("**FAILED RUNS**: 10\n**wall:** 3")
        assert finding.failed_runs == 10
        assert finding.cost == {"wall_minutes": 3.0}

    @pytest.mark.parametrize("body", [None, "", 123, ["x"]])
    def test_empty_and_non_string_body(self, body: Any) -> None:
        finding = loop_queue.parse_finding(body)
        assert finding.failed_runs is None
        assert finding.cost == {}
        assert finding.source == "none"


class TestHardening:
    """Bad numbers make one issue unparsed. They never crash the queue."""

    @pytest.mark.parametrize(
        "raw",
        [
            '{"failed_runs": 12, "cost": {"tokens": NaN}}',
            '{"failed_runs": 12, "cost": {"tokens": Infinity}}',
            '{"failed_runs": 12, "cost": {"tokens": -Infinity}}',
            '{"failed_runs": 12, "cost": {"tokens": 1e999}}',
        ],
    )
    def test_non_finite_json_is_rejected(self, raw: str) -> None:
        queue = loop_queue.build_queue([issue(1, _body(raw))], {}, CONFIG)
        assert [i["issue"] for i in queue["unparsed"]] == [1]
        assert queue["ready"] == []

    @pytest.mark.parametrize(
        ("raw", "fragment"),
        [
            ('{"failed_runs": 12, "cost": {"tokens": -5, "retries": 1}}', "cost.tokens"),
            ('{"failed_runs": 12, "cost": {"retries": "two"}}', "cost.retries"),
            ('{"failed_runs": 12, "cost": {"retries": true}}', "cost.retries"),
            ('{"failed_runs": -3, "cost": {"retries": 1}}', "failed_runs"),
            ('{"failed_runs": 2.5, "cost": {"retries": 1}}', "failed_runs"),
            ('{"failed_runs": true, "cost": {"retries": 1}}', "failed_runs"),
            ('{"failed_runs": 12, "cost": [1]}', "cost must be"),
        ],
    )
    def test_bad_values_leave_the_issue_unparsed(self, raw: str, fragment: str) -> None:
        finding = loop_queue.parse_finding(_body(raw))
        assert any(fragment in p for p in finding.problems)
        queue = loop_queue.build_queue([issue(1, _body(raw))], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1
        assert queue["counts"]["ready"] == 0

    def test_integer_too_large_for_a_float(self) -> None:
        raw = '{"failed_runs": 12, "cost": {"tokens": 1' + "0" * 400 + "}}"
        queue = loop_queue.build_queue([issue(1, _body(raw))], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1
        assert any("cost.tokens" in p for p in queue["unparsed"][0]["problems"])

    def test_prose_number_that_overflows(self) -> None:
        body = "Failed runs: 12\nTokens: " + "9" * 400
        queue = loop_queue.build_queue([issue(1, body)], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1

    def test_prose_failed_runs_beyond_int_string_limit(self) -> None:
        body = "Failed runs: " + "9" * 5000 + "\nRetries: 1"
        queue = loop_queue.build_queue([issue(1, body)], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1

    def test_prose_malformed_decimal(self) -> None:
        queue = loop_queue.build_queue([issue(1, "Failed runs: 12\nWall: 1.2.3")], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1

    def test_finite_inputs_whose_cost_overflows(self) -> None:
        raw = '{"failed_runs": 12, "cost": {"blocked_hours": 1e308}}'
        queue = loop_queue.build_queue([issue(1, _body(raw))], {}, CONFIG)
        assert queue["counts"]["unparsed"] == 1
        assert any("not finite" in p for p in queue["unparsed"][0]["problems"])

    def test_one_bad_issue_does_not_hide_the_others(self) -> None:
        issues = [
            issue(1, _body('{"failed_runs": 12, "cost": {"tokens": NaN}}')),
            issue(2, "Failed runs: 20\nRetries: 3"),
            issue(3, None),
        ]
        queue = loop_queue.build_queue(issues, {}, CONFIG)
        assert [i["issue"] for i in queue["ready"]] == [2]
        assert sorted(i["issue"] for i in queue["unparsed"]) == [1, 3]


class TestCost:
    def test_formula(self) -> None:
        cost = {"tokens": 100000.0, "wall_minutes": 5.0, "retries": 3.0, "blocked_hours": 0.5}
        # 100000 / 50000 + 5 + 3 * 2 + 0.5 * 60 = 2 + 5 + 6 + 30
        assert loop_queue.compute_cost_agent_minutes(cost, CONFIG["cost_ranking"]) == 43.0

    def test_missing_parts_are_zero(self) -> None:
        ranking = CONFIG["cost_ranking"]
        assert loop_queue.compute_cost_agent_minutes({"retries": 2.0}, ranking) == 4.0
        assert loop_queue.compute_cost_agent_minutes({}, ranking) == 0.0


class TestClassify:
    def test_unparsed_without_failed_runs(self) -> None:
        finding = loop_queue.parse_finding("Tokens: 500000")
        assert loop_queue.classify_finding(finding, [], CONFIG) == "unparsed"

    def test_unparsed_without_cost_part(self) -> None:
        finding = loop_queue.parse_finding("Failed runs: 50")
        assert loop_queue.classify_finding(finding, [], CONFIG) == "unparsed"

    def test_below_threshold_at_nine_ready_at_ten(self) -> None:
        nine = loop_queue.parse_finding("Failed runs: 9\nRetries: 1")
        ten = loop_queue.parse_finding("Failed runs: 10\nRetries: 1")
        assert loop_queue.classify_finding(nine, [], CONFIG) == "below_threshold"
        assert loop_queue.classify_finding(ten, [], CONFIG) == "ready"

    def test_attempt_marker_wins_over_ready_and_unparsed(self) -> None:
        marked = ["thanks", "x <!-- attempt --> y"]
        ready = loop_queue.parse_finding("Failed runs: 50\nRetries: 1")
        garbage = loop_queue.parse_finding("nothing useful")
        assert loop_queue.classify_finding(ready, marked, CONFIG) == "attempted"
        assert loop_queue.classify_finding(garbage, marked, CONFIG) == "attempted"

    def test_other_comments_do_not_mark_attempted(self) -> None:
        finding = loop_queue.parse_finding("Failed runs: 50\nRetries: 1")
        assert loop_queue.classify_finding(finding, ["plain", ""], CONFIG) == "ready"


class TestBuildQueue:
    def test_ranking_cost_then_runs_then_age(self) -> None:
        issues = [
            issue(1, "Failed runs: 10\nRetries: 5", "2026-03-01T00:00:00Z"),  # cost 10
            issue(2, "Failed runs: 30\nRetries: 5", "2026-03-02T00:00:00Z"),  # cost 10, more runs
            issue(3, "Failed runs: 10\nRetries: 5", "2026-02-01T00:00:00Z"),  # cost 10, older
            issue(4, "Failed runs: 10\nRetries: 50", "2026-04-01T00:00:00Z"),  # cost 100
        ]
        queue = loop_queue.build_queue(issues, {}, CONFIG)
        assert [item["issue"] for item in queue["ready"]] == [4, 2, 3, 1]
        assert queue["ready"][0]["cost_agent_minutes"] == 100.0

    def test_groups_counts_and_pr_skip(self) -> None:
        issues = [
            issue(1, "Failed runs: 20\nRetries: 1"),
            issue(2, "Failed runs: 3\nRetries: 1"),
            issue(3, "free text only"),
            issue(4, "Failed runs: 20\nRetries: 1"),
            issue(5, "Failed runs: 20\nRetries: 1", pull_request={"url": "x"}),
        ]
        queue = loop_queue.build_queue(issues, {4: ["<!-- attempt -->"]}, CONFIG)
        assert queue["label"] == "friction"
        assert queue["counts"] == {
            "ready": 1,
            "below_threshold": 1,
            "unparsed": 1,
            "attempted": 1,
            "total": 4,
        }
        assert [i["issue"] for i in queue["attempted"]] == [4]
        item = queue["ready"][0]
        assert {"issue", "title", "url", "created_at", "failed_runs", "cost"} <= set(item)


class TestQueueCommand:
    def _patch(
        self, monkeypatch: pytest.MonkeyPatch, issues: list[dict], comments: dict[int, list[dict]]
    ) -> list[int]:
        fetched: list[int] = []
        monkeypatch.setattr(
            github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r")
        )
        monkeypatch.setattr(github, "fetch_issues", lambda o, r, label, state: issues)

        def fetch_comments(owner: str, repo: str, number: int) -> list[dict]:
            fetched.append(number)
            return comments[number]

        monkeypatch.setattr(github, "fetch_comments", fetch_comments)
        return fetched

    def test_comments_fetched_only_when_present(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        issues = [
            issue(1, "Failed runs: 20\nRetries: 1", comments=1),
            issue(2, "Failed runs: 20\nRetries: 1", comments=0),
        ]
        marker = {"body": ATTEMPT_MARKER, "author_association": "OWNER"}
        fetched = self._patch(monkeypatch, issues, {1: [marker]})
        assert cli.main(["queue"]) == EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert fetched == [1]
        assert [i["issue"] for i in out["attempted"]] == [1]
        assert [i["issue"] for i in out["ready"]] == [2]

    @pytest.mark.parametrize("association", ["NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", None])
    def test_forged_attempt_marker_is_ignored(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        association: str | None,
    ) -> None:
        issues = [issue(1, "Failed runs: 20\nRetries: 1", comments=1)]
        forged = {"body": ATTEMPT_MARKER, "author_association": association}
        self._patch(monkeypatch, issues, {1: [forged]})
        assert cli.main(["queue"]) == EXIT_OK
        out = json.loads(capsys.readouterr().out)
        assert [i["issue"] for i in out["ready"]] == [1]
        assert out["attempted"] == []

    @pytest.mark.parametrize("association", ["OWNER", "MEMBER", "COLLABORATOR"])
    def test_trusted_associations_count(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        association: str,
    ) -> None:
        issues = [issue(1, "Failed runs: 20\nRetries: 1", comments=1)]
        trusted = {"body": ATTEMPT_MARKER, "author_association": association}
        self._patch(monkeypatch, issues, {1: [trusted]})
        assert cli.main(["queue"]) == EXIT_OK
        assert [i["issue"] for i in json.loads(capsys.readouterr().out)["attempted"]] == [1]
