"""The Forge reads the hub answer (issue #8535)."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.forge.hub import QUERY, hub_call, parse_results
from scripts.forge.schema import ForgeError
from tests.forge.forge_helpers import (
    NEXT,
    OTHER_PICK,
    WEEK,
    hub_results,
    hub_rows,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.forge.hub import HubHalves
    from scripts.friction_judge.schema import JsonValue

SOL = "gpt-6.2-sol@high"
MEASURED = "p.is_error = 0 AND p.output_tokens > 0"


@pytest.mark.parametrize(
    "clause",
    [
        "ts >= {start:DateTime64(6, 'UTC')} AND ts < {end:DateTime64(6, 'UTC')}",
        "session_id != '' AND concat(model, '@', effort) IN {picks:Array(String)}",
        "PARTITION BY pick ORDER BY first_ts, session_id",
        "if(rank <= intDiv(total, 2), 1, 2)",
        "countIf(p.is_error = 1) AS errors",
        f"countIf({MEASURED}) AS measured",
        f"quantileExactIf(0.5)(p.output_tokens, {MEASURED}) AS output_p50",
        f"quantileExactIf(0.9)(p.output_tokens, {MEASURED}) AS output_p90",
        "input_tokens + output_tokens + cache_write_tokens AS fresh_tokens",
        "sum(fresh_tokens) AS fresh FROM picked GROUP BY pick, session_id",
        "arrayReduce('quantileExact(0.5)', groupUniqArray((p.session_id, l.fresh)).2)",
    ],
)
def test_the_hub_query_keeps_each_rule_of_a_profile(clause: str) -> None:
    # No ClickHouse runs here, so these pin the text that a live run checked.
    expect(clause in " ".join(QUERY.split()), f"the hub query lost: {clause}")


def test_the_hub_call_binds_the_picks_and_the_window() -> None:
    expect_equal(
        hub_call([OTHER_PICK], WEEK)["params"],
        {"picks": [SOL], "start": "2026-12-01 00:00:00", "end": "2026-12-08 00:00:00"},
    )


def answer_of(rows: list[JsonValue]) -> HubHalves:
    answer = parse_results(hub_results(rows), [OTHER_PICK], WEEK)[SOL]
    if answer is None:
        pytest.fail("the hub answer is empty")
    return answer


def test_hub_results_become_metrics() -> None:
    whole = answer_of(hub_rows())["whole"]
    expect_equal((whole["request_error_rate"], whole["completeness"]), (0.01, 1.0))
    expect_equal((whole["output_tokens_p50"], whole["output_tokens_p90"]), (220.0, 580.0))
    expect_equal(whole["fresh_tokens_per_session_p50"], 9000.0)
    expect_equal(whole["tool_share"], None)


def test_hub_requests_without_output_give_no_percentile() -> None:
    rows: list[JsonValue] = [
        [SOL, half, n, n, 0, 0, 0, 0, 7] for half, n in ((0, 2), (1, 1), (2, 1))
    ]
    whole = answer_of(rows)["whole"]
    expect_equal((whole["completeness"], whole["output_tokens_p50"]), (0.0, None))
    expect_equal(whole["fresh_tokens_per_session_p50"], None)


def test_hub_results_for_another_window_are_refused() -> None:
    with pytest.raises(ForgeError, match="another window"):
        parse_results(hub_results(hub_rows(), NEXT), [OTHER_PICK], WEEK)


def test_hub_results_accept_a_silent_pick_and_a_single_session() -> None:
    expect_equal(parse_results(hub_results([]), [OTHER_PICK], WEEK), {SOL: None})
    rows: list[JsonValue] = [[SOL, half, 1, 4, 0, 4, 200, 500, 7] for half in (0, 2)]
    expect_equal(answer_of(rows)["first"]["sessions"], 0)


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"params": {}},
        {**hub_results([]), "result": {"rows": "x"}},
        {**hub_results([]), "result": {"columns": [], "rows": hub_rows()}},
        hub_results([[SOL, 0, "x", 1, 1, 1, 1, 1, 1]]),
        hub_results([[SOL, 0, 1]]),
        hub_results([[]]),
        hub_results([7]),
        hub_results([{"pick": SOL}]),
        hub_results([*hub_rows(), hub_rows()[0]]),
        hub_results([*hub_rows()[:2], [SOL, 2.5, 40, 100, 1, 99, 230, 590, 8900]]),
        hub_results([*hub_rows(), *hub_rows("acme@high")]),
        # The counts add up, and the last half has more outcomes than requests.
        hub_results(
            [
                [SOL, 0, 80, 200, 3, 198, 220, 580, 9000],
                hub_rows()[1],
                [SOL, 2, 40, 100, 2, 99, 230, 590, 8900],
            ]
        ),
        # Two sessions fill both halves, so the first half is missing here.
        hub_results([[SOL, half, 2, 4, 0, 4, 200, 500, 7] for half in (0, 2)]),
        hub_results(hub_rows()[1:2]),
        hub_results([hub_rows()[0], hub_rows()[2]]),
    ],
)
def test_hub_results_refuse_another_shape(data: JsonValue) -> None:
    with pytest.raises(ForgeError):
        parse_results(data, [OTHER_PICK], WEEK)


@pytest.mark.parametrize(("column", "count"), [(2, 81), (3, 201), (4, 1), (5, 197)])
def test_hub_results_refuse_halves_that_do_not_add_up(column: int, count: int) -> None:
    whole = cast("list[int]", hub_rows()[0])
    whole[column] = count
    with pytest.raises(ForgeError, match="do not add up"):
        parse_results(hub_results([cast("JsonValue", whole), *hub_rows()[1:]]), [OTHER_PICK], WEEK)


@pytest.mark.parametrize("count", [float("nan"), float("inf"), -1, 10**400])
@pytest.mark.parametrize("column", [1, 2, 6])
def test_hub_results_refuse_a_number_that_is_no_count(count: float, column: int) -> None:
    *others, last = hub_rows()
    row = cast("list[JsonValue]", last)
    row[column] = count
    with pytest.raises(ForgeError, match="hub answer row is malformed"):
        parse_results(hub_results([*others, row]), [OTHER_PICK], WEEK)
