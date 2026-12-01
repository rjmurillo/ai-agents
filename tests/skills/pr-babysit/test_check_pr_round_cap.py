"""Tests for check_pr_round_cap.py (issue #5056).

pr-autofix's T3/T4 thread-fix loop had no machine-enforced cap on how many
fix/review rounds it runs against one PR. Incidents ran 11-18 rounds over
multi-hour spans before a human intervened (46h wall clock for PR #1887; see
`.project-toolkit/retrospective/2026-05-05-pr-1887-iteration-paradox.md`). This script
is the machine-checked circuit breaker: it records one round per call and
returns ESCALATE when either the round count or the wall-clock budget is
exceeded, mirroring the JSON-envelope contract `check_pr_live_state.py`
already established (issue #2455).

Exit codes follow ADR-035:
    0 - round recorded, under both caps (ACT)
    1 - a cap is exceeded (ESCALATE)
    2 - Config or usage error
    3 - External error (API failure, or the PR was not found: Error.Type NotFound)
    4 - Auth error
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from tests.skills.claude_skills_import import import_cached_module

if TYPE_CHECKING:
    from round_cap_harness import MainHarness
    from round_cap_harness import round_cap_module as _mod
else:
    _harness = import_cached_module(
        "tests/skills/pr-babysit/round_cap_harness.py", "round_cap_harness"
    )
    MainHarness = _harness.MainHarness
    _mod = _harness.round_cap_module

main = _mod.main
build_parser = _mod.build_parser
evaluate_round_cap = _mod.evaluate_round_cap
parse_marker = _mod.parse_marker
render_state_marker = _mod.render_state_marker
render_escalation_comment = _mod.render_escalation_comment
select_latest_state = _mod.select_latest_state
RoundCapStoreError = _mod.RoundCapStoreError


# ---------------------------------------------------------------------------
# build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_pull_request_required(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args([])

    def test_defaults_without_env(self, monkeypatch):
        monkeypatch.delenv("PR_AUTOFIX_MAX_ROUNDS", raising=False)
        monkeypatch.delenv("PR_AUTOFIX_MAX_ROUND_HOURS", raising=False)
        args = build_parser().parse_args(["--pull-request", "123"])
        assert args.pull_request == 123
        assert args.max_rounds == 5
        assert args.max_hours == 4.0

    def test_env_var_overrides_default(self, monkeypatch):
        monkeypatch.setenv("PR_AUTOFIX_MAX_ROUNDS", "3")
        monkeypatch.setenv("PR_AUTOFIX_MAX_ROUND_HOURS", "1.5")
        args = build_parser().parse_args(["--pull-request", "1"])
        assert args.max_rounds == 3
        assert args.max_hours == 1.5

    def test_cli_flag_overrides_env(self, monkeypatch):
        monkeypatch.setenv("PR_AUTOFIX_MAX_ROUNDS", "3")
        args = build_parser().parse_args(
            ["--pull-request", "1", "--max-rounds", "10"],
        )
        assert args.max_rounds == 10


# ---------------------------------------------------------------------------
# evaluate_round_cap: the pure decision function
# ---------------------------------------------------------------------------


class TestEvaluateRoundCap:
    def test_first_round_with_no_prior_state_is_act(self):
        now = datetime.now(UTC)
        result = evaluate_round_cap(None, now, max_rounds=5, max_hours=4.0)
        assert result["action"] == "ACT"
        assert result["round"] == 1
        assert result["state"]["first_seen"] == now.isoformat()

    def test_round_below_cap_is_act(self):
        now = datetime.now(UTC)
        state = {"round": 3, "first_seen": now.isoformat(), "last_round_at": now.isoformat()}
        result = evaluate_round_cap(state, now, max_rounds=5, max_hours=4.0)
        assert result["action"] == "ACT"
        assert result["round"] == 4

    def test_round_exactly_at_cap_escalates(self):
        """Cap not yet reached (4/5) proceeds; the 5th recorded round trips it."""
        now = datetime.now(UTC)
        state = {"round": 4, "first_seen": now.isoformat(), "last_round_at": now.isoformat()}
        result = evaluate_round_cap(state, now, max_rounds=5, max_hours=4.0)
        assert result["round"] == 5
        assert result["action"] == "ESCALATE"
        assert "round cap reached" in result["reason"]

    def test_wall_clock_budget_exceeded_independent_of_round_count(self):
        """Round count is well under cap; only the elapsed time is over budget."""
        now = datetime.now(UTC)
        first_seen = now - timedelta(hours=5)
        state = {
            "round": 1,
            "first_seen": first_seen.isoformat(),
            "last_round_at": first_seen.isoformat(),
        }
        result = evaluate_round_cap(state, now, max_rounds=5, max_hours=4.0)
        assert result["round"] == 2  # well under the round cap
        assert result["action"] == "ESCALATE"
        assert "wall-clock budget exceeded" in result["reason"]

    def test_corrupted_first_seen_restarts_clock_instead_of_crashing(self):
        now = datetime.now(UTC)
        state = {"round": 2, "first_seen": "not-a-timestamp", "last_round_at": ""}
        result = evaluate_round_cap(state, now, max_rounds=5, max_hours=4.0)
        assert result["action"] == "ACT"
        assert result["elapsed_hours"] == 0.0

    def test_missing_round_key_treated_as_zero(self):
        now = datetime.now(UTC)
        state = {"first_seen": now.isoformat()}
        result = evaluate_round_cap(state, now, max_rounds=5, max_hours=4.0)
        assert result["round"] == 1


# ---------------------------------------------------------------------------
# Marker parse / render round-trip
# ---------------------------------------------------------------------------


class TestMarkerRoundTrip:
    def test_render_then_parse_round_trips(self):
        state = {
            "round": 2,
            "first_seen": "2026-01-01T00:00:00+00:00",
            "last_round_at": "2026-01-01T01:00:00+00:00",
        }
        body = render_state_marker(state)
        parsed = parse_marker(body, _mod._STATE_MARKER)
        assert parsed == state

    def test_parse_marker_missing_prefix_returns_none(self):
        assert parse_marker("just a regular comment", _mod._STATE_MARKER) is None

    def test_parse_marker_missing_close_token_returns_none(self):
        body = f"{_mod._STATE_MARKER}{{'round': 1}}"  # no closing -->
        assert parse_marker(body, _mod._STATE_MARKER) is None

    def test_parse_marker_malformed_json_returns_none(self):
        body = f"{_mod._STATE_MARKER}not json at all-->"
        assert parse_marker(body, _mod._STATE_MARKER) is None

    def test_state_and_escalation_markers_are_distinct_prefixes(self):
        """A state marker must never be mistaken for an escalation marker."""
        state = {"round": 1, "first_seen": "x", "last_round_at": "y"}
        state_body = render_state_marker(state)
        assert parse_marker(state_body, _mod._ESCALATION_MARKER) is None

    def test_select_latest_state_returns_last_match(self):
        comments = [
            {"body": render_state_marker({"round": 1, "first_seen": "a", "last_round_at": "a"})},
            {"body": "unrelated human comment"},
            {"body": render_state_marker({"round": 2, "first_seen": "a", "last_round_at": "b"})},
        ]
        latest = select_latest_state(comments, _mod._STATE_MARKER)
        assert latest["round"] == 2

    def test_select_latest_state_no_match_returns_none(self):
        assert select_latest_state([{"body": "hello"}], _mod._STATE_MARKER) is None

    def test_render_escalation_comment_carries_marker_and_numbers(self):
        body = render_escalation_comment(
            pr_number=42,
            round_count=5,
            max_rounds=5,
            elapsed_hours=2.3,
            max_hours=4.0,
            reason="round cap reached: 5 rounds recorded (cap: 5)",
        )
        assert _mod._ESCALATION_MARKER in body
        assert "#42" in body
        assert "Rounds recorded: 5 (cap: 5)" in body


# ---------------------------------------------------------------------------
# main(): envelope shape, exit codes, escalation idempotency
# ---------------------------------------------------------------------------


class TestMain(MainHarness):
    def test_first_round_acts_and_exits_zero(self, capsys):
        patches = self._patch_common(list_comments_result=[])
        with (
            patches[0],
            patches[1],
            patches[2],
            patch("check_pr_round_cap._post_comment") as post_mock,
        ):
            rc = main(["--pull-request", "7", "--output-format", "json"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["Success"] is True
        data = out["Data"]
        assert data["action"] == "ACT"
        assert data["round"] == 1
        assert data["pull_request"] == 7
        assert data["escalation_posted"] is False
        # State marker persisted, no escalation comment posted.
        assert post_mock.call_count == 1

    def test_envelope_shape_has_all_documented_fields(self, capsys):
        patches = self._patch_common(list_comments_result=[])
        with patches[0], patches[1], patches[2], patch("check_pr_round_cap._post_comment"):
            main(["--pull-request", "7", "--output-format", "json"])
        out = json.loads(capsys.readouterr().out)
        data = out["Data"]
        expected_keys = {
            "pull_request",
            "owner",
            "repo",
            "round",
            "max_rounds",
            "elapsed_hours",
            "max_hours",
            "first_seen",
            "action",
            "reason",
            "escalation_posted",
        }
        assert expected_keys <= data.keys()

    def test_cap_exactly_reached_escalates_and_exits_one(self, capsys):
        now = datetime.now(UTC)
        prior = render_state_marker(
            {"round": 4, "first_seen": now.isoformat(), "last_round_at": now.isoformat()},
        )
        patches = self._patch_common(list_comments_result=[{"body": prior}])
        with (
            patches[0],
            patches[1],
            patches[2],
            patch("check_pr_round_cap._post_comment") as post_mock,
        ):
            rc = main(
                [
                    "--pull-request",
                    "7",
                    "--max-rounds",
                    "5",
                    "--max-hours",
                    "4",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 1
        out = json.loads(capsys.readouterr().out)
        data = out["Data"]
        assert data["action"] == "ESCALATE"
        assert data["round"] == 5
        assert data["escalation_posted"] is True
        # State marker + escalation notice: two comment posts.
        assert post_mock.call_count == 2

    def test_wall_clock_exceeded_escalates_regardless_of_round_count(self, capsys):
        now = datetime.now(UTC)
        first_seen = now - timedelta(hours=10)
        prior = render_state_marker(
            {
                "round": 1,
                "first_seen": first_seen.isoformat(),
                "last_round_at": first_seen.isoformat(),
            },
        )
        patches = self._patch_common(list_comments_result=[{"body": prior}])
        with patches[0], patches[1], patches[2], patch("check_pr_round_cap._post_comment"):
            rc = main(
                [
                    "--pull-request",
                    "7",
                    "--max-rounds",
                    "5",
                    "--max-hours",
                    "4",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 1
        out = json.loads(capsys.readouterr().out)
        data = out["Data"]
        assert data["action"] == "ESCALATE"
        assert data["round"] == 2  # nowhere near the round cap
        assert "wall-clock" in data["reason"]

    def test_escalation_note_not_duplicated_on_repeat_call(self, capsys):
        now = datetime.now(UTC)
        prior_state = render_state_marker(
            {"round": 5, "first_seen": now.isoformat(), "last_round_at": now.isoformat()},
        )
        prior_escalation = f"{_mod._ESCALATION_MARKER}{{}}{_mod._MARKER_CLOSE}\nalready escalated"
        patches = self._patch_common(
            list_comments_result=[{"body": prior_state}, {"body": prior_escalation}],
        )
        with (
            patches[0],
            patches[1],
            patches[2],
            patch("check_pr_round_cap._post_comment") as post_mock,
        ):
            rc = main(
                [
                    "--pull-request",
                    "7",
                    "--max-rounds",
                    "5",
                    "--max-hours",
                    "4",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 1
        out = json.loads(capsys.readouterr().out)
        assert out["Data"]["escalation_posted"] is False
        # Issue #5477: a repeat blocked call is silent, no state marker either.
        assert post_mock.call_count == 0

    def test_comment_fetch_failure_emits_json_error_envelope_and_exits_three(self, capsys):
        patches = self._patch_common(
            list_comments_error=RoundCapStoreError("comment list exited 1: boom"),
        )
        with patches[0], patches[1], patches[2]:
            with pytest.raises(SystemExit) as exc_info:
                main(["--pull-request", "7", "--output-format", "json"])
        assert exc_info.value.code == 3
        out = json.loads(capsys.readouterr().out)
        assert out["Success"] is False
        assert out["Error"]["Code"] == 3
        assert out["Error"]["Type"] == "ApiError"

    def test_comment_fetch_pr_not_found_exits_three_with_not_found_type(self, capsys):
        patches = self._patch_common(
            list_comments_error=RoundCapStoreError(
                "comment list exited 1: gh: Not Found (HTTP 404)"
            ),
        )
        with patches[0], patches[1], patches[2]:
            with pytest.raises(SystemExit) as exc_info:
                main(["--pull-request", "7", "--output-format", "json"])
        assert exc_info.value.code == 3
        out = json.loads(capsys.readouterr().out)
        assert out["Error"]["Code"] == 3
        assert out["Error"]["Type"] == "NotFound"

    def test_state_persist_failure_emits_json_error_envelope_and_exits_three(self, capsys):
        patches = self._patch_common(list_comments_result=[])
        with (
            patches[0],
            patches[1],
            patches[2],
            patch(
                "check_pr_round_cap._post_comment",
                side_effect=RoundCapStoreError("comment post exited 1: boom"),
            ),
        ):
            with pytest.raises(SystemExit) as exc_info:
                main(["--pull-request", "7", "--output-format", "json"])
        assert exc_info.value.code == 3
        out = json.loads(capsys.readouterr().out)
        assert out["Success"] is False
        assert out["Error"]["Code"] == 3

    def test_escalation_note_post_failure_is_non_fatal(self, capsys):
        """Losing the human-readable note must not crash the gate (issue #5056
        item 4: the state persisted and the ESCALATE verdict must still fire)."""
        now = datetime.now(UTC)
        prior = render_state_marker(
            {"round": 4, "first_seen": now.isoformat(), "last_round_at": now.isoformat()},
        )
        patches = self._patch_common(list_comments_result=[{"body": prior}])

        def _post_side_effect(owner, repo, pr_number, body):
            if _mod._ESCALATION_MARKER in body:
                raise RoundCapStoreError("comment post exited 1: rate limited")
            return None

        with (
            patches[0],
            patches[1],
            patches[2],
            patch(
                "check_pr_round_cap._post_comment",
                side_effect=_post_side_effect,
            ),
        ):
            rc = main(
                [
                    "--pull-request",
                    "7",
                    "--max-rounds",
                    "5",
                    "--max-hours",
                    "4",
                    "--output-format",
                    "json",
                ]
            )
        assert rc == 1
        out = json.loads(capsys.readouterr().out)
        assert out["Data"]["action"] == "ESCALATE"
        assert out["Data"]["escalation_posted"] is False
