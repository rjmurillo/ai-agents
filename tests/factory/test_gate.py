from __future__ import annotations

import pytest

from scripts.factory import loop_gate
from scripts.factory.loop_judge import parse_judge_body
from tests.factory.factory_helpers import CONFIG, REAL_CONFIG, check_equal, check_flag

JUDGE = REAL_CONFIG["judge_format"]
BODY = """Friction class: `agent-tool`. Source: `actions`.

## Measured cost

- 2 runner_minutes_on_failed_runs (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)

## Evidence

- {total}: 7 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
- failed_runs: 7 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
- failure_rate: 1 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
"""


@pytest.mark.parametrize(
    ("failed", "total", "expected"),
    [
        (10, None, "count"),
        (10, 10, "count"),
        (7, 7, "rate"),
        (3, 5, "rate"),
        (2, 5, None),
        (4, 4, None),
        (9, 100, None),
        (7, None, None),
        (None, 7, None),
        (0, 7, None),
    ],
)
def test_the_gate_path(failed: int | None, total: int | None, expected: str | None) -> None:
    check_equal(loop_gate.gate_path(failed, total, CONFIG), expected, "gate path")


def test_the_count_path_wins_when_both_hold() -> None:
    check_equal(loop_gate.gate_path(12, 12, CONFIG), "count", "gate path")


def test_a_rate_exactly_at_the_floor_qualifies() -> None:
    check_equal(loop_gate.gate_path(5, 10, CONFIG), "rate", "gate path")


@pytest.mark.parametrize(
    ("failed", "total", "expected"),
    [(7, 7, 1.0), (1, 3, 0.3333), (0, 4, 0.0), (7, None, None), (None, 7, None), (3, 0, None)],
)
def test_the_failure_rate(failed: int | None, total: int | None, expected: float | None) -> None:
    check_equal(loop_gate.failure_rate(failed, total), expected, "rate")


@pytest.mark.parametrize("key", ["total_runs", "completed_runs"])
def test_the_judge_reads_either_total_key(key: str) -> None:
    parsed = parse_judge_body(BODY.format(total=key), JUDGE)
    check_equal([parsed.data["failed_runs"], parsed.data["total_runs"]], [7, 7], "runs")
    check_equal(parsed.problems, [], "problems")


def test_the_canonical_total_key_wins_over_the_alias() -> None:
    body = BODY.format(total="completed_runs") + "- total_runs: 9 (x)\n"
    check_equal(parse_judge_body(body, JUDGE).data["total_runs"], 9, "total")


def test_a_body_with_no_total_has_none() -> None:
    body = BODY.format(total="denials")
    check_flag("total_runs" in parse_judge_body(body, JUDGE).data, "has total", expected=False)


def test_a_total_that_is_not_a_whole_number_is_a_problem() -> None:
    body = BODY.format(total="total_runs").replace("total_runs: 7", "total_runs: lots")
    check_equal(len(parse_judge_body(body, JUDGE).problems), 1, "problems")
