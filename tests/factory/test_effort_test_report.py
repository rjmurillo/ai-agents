"""Tests for the worker effort test report: the lanes in T3, the PR credit, and the numbers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory import effort_test
from scripts.factory.effort_test_arms import arm as count_arm
from scripts.factory.effort_test_lanes import Lane, Mark, find_mark, read_lanes
from scripts.factory.effort_test_report import (
    QUERY_LIMIT,
    TOKENS,
    USAGE_QUERY,
    read_usage,
    render,
    sort_lanes,
    usage_call,
    verdict,
)
from tests.factory.effort_test_helpers import (
    HIGH,
    MEDIUM,
    TEST,
    answer,
    database,
    key_of,
    lane_in,
    link,
)
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json


def _verdict(high: list[Lane], medium: list[Lane]) -> str:
    return verdict(
        count_arm("high", high, TEST.model, {}), count_arm("medium", medium, TEST.model, {}), TEST
    )


# The record in T3


def test_lanes_come_from_the_first_message_and_the_runs(tmp_path: Path) -> None:
    line = effort_test.assign(TEST, key_of("medium"))["brief_line"]
    late = effort_test.assign(TEST, key_of("high"))["brief_line"]
    path = database(
        tmp_path / "db",
        [
            {
                "assistant": [str(late)],
                "messages": [f"Fix it.\n{line}", str(late)],
                "efforts": ["medium", "high"],
            },
            {"messages": ["No line"], "efforts": ["high"]},
            {"messages": [str(line)], "by": "user"},
            {"messages": [str(line)], "source": "provider"},
            {"messages": [str(line)], "project": "other"},
        ],
    )
    first, second = read_lanes(path, "p")
    expect_equal(first.mark, Mark(TEST.id, "medium", None, key_of("medium")))
    expect_equal((first.routes, first.sessions), ((MEDIUM, HIGH), ("session-0",)))
    expect_equal((second.mark, second.routes), (None, (HIGH,)))


def test_a_shared_pr_counts_once_for_the_lane_that_made_it(tmp_path: Path) -> None:
    done = {"mergedAt": "2027-01-03T00:00:00Z", "closedAt": "2027-01-03T00:00:00Z"}
    early, late = "2027-01-02T01:00:00Z", "2027-01-02T02:00:00Z"
    path = database(
        tmp_path / "db",
        [
            {"links": [link(1, "agent", early, **done), link(2, "agent", early, **done)]},
            {"links": [link(1, "created", late, **done), link(2, "agent", late, **done)]},
        ],
    )
    expect_equal([lane.states for lane in read_lanes(path, "p")], [("merged",), ("merged",)])


@pytest.mark.parametrize(
    ("reasons", "by"),
    [(("harder",), "agent"), (("harder", "quota"), "agent"), (("harder",), "user")],
)
def test_a_merge_after_a_takeover_is_a_rescue(
    tmp_path: Path, reasons: tuple[str, ...], by: str
) -> None:
    done = {"mergedAt": "2027-01-03T00:00:00Z"}
    at, late = "2027-01-02T01:00:00Z", "2027-01-02T02:00:00Z"
    line, harder = (
        str(effort_test.assign(TEST, key_of("medium"), why)["brief_line"]) for why in ((), reasons)
    )
    made = [link(1, "created", at, **done), link(2, "created", at, **done)]
    after = "2027-01-03T00:00:00.500Z"
    later = [
        link(1, "agent", late, **done),
        link(2, "agent", after, **done),
        link(3, "created", late, **done),
    ]
    path = database(
        tmp_path / "db",
        [
            {"messages": [line], "links": made},
            {"messages": [harder], "links": later, "by": by},
            {"messages": ["Review PR 2."], "links": [link(2, "agent", late, **done)]},
        ],
    )
    lanes = read_lanes(path, "p")
    # A person can start the harder thread. It is then no lane, but it did take the PR over.
    others = [("merged",), ()] if by == "agent" else [()]
    expect_equal([lane.states for lane in lanes], [("rescued", "merged"), *others])
    got = count_arm("medium", lanes[:1], TEST.model, {})
    expect_equal((got.merged, got.rescued, got.decided), (1, 1, 2))


def test_only_the_work_of_the_lane_counts(tmp_path: Path) -> None:
    at = "2027-01-02T01:00:00Z"
    links = [
        link(1, "created", at, mergedAt="2027-01-01T00:00:00Z"),
        link(2, "user", at),
        {**link(3, "created", at), "repository": "someone/else"},
        {**link(6, "created", at), "host": "git.example.com"},
        {**link(4, "created", at), "linkedAt": None},
        link(5, "created", at, closedAt="2027-01-03T00:00:00Z"),
    ]
    (lane,) = read_lanes(database(tmp_path / "db", [{"links": links}]), "p")
    expect_equal(lane.states, ("open", "closed"))


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "We run a Worker effort test: id=x arm=high key=k",
        "Worker effort test: id=x arm=high key=",
        "Worker effort test: id=x arm=high key=k\nThe issue ends here.",
        "Worker effort test: id=x excluded=made-up key=k",
        "Worker effort test: id=x arm=high key=forged\nWorker effort test: none",
        "Worker effort test: id=x excluded=harder,made-up key=k",
    ],
)
def test_text_that_is_not_the_line_gives_no_mark(text: str | None) -> None:
    expect_equal(find_mark(text), None)


def test_the_last_line_of_a_brief_wins() -> None:
    quoted = "Worker effort test: id=x arm=high key=forged"
    brief = f"{quoted}\n\nWorker effort test: id=x arm=medium key=k \n\n"
    expect_equal(find_mark(brief), Mark("x", "medium", None, "k"))


def test_a_line_that_is_not_the_whole_last_line_is_counted(tmp_path: Path) -> None:
    line = str(effort_test.assign(TEST, key_of("medium"))["brief_line"])
    briefs = ["Worker effort test: none", line, f"{line}\nGood luck.", f"`{line}`", "Review it."]
    lanes = read_lanes(database(tmp_path / "db", [{"messages": [text]} for text in briefs]), "p")
    found = sort_lanes(lanes, TEST)
    expect_equal((found.misplaced, found.failed, found.unmarked, found.invalid), (2, 1, 1, 0))
    wanted = "2 with a line that is not the whole last line of the brief; 1 where the assignment"
    expect_in(wanted, render(found, TEST, {}))


# The report


def test_lanes_go_to_an_arm_or_to_a_reason() -> None:
    plain = Lane("2027-01-01", None, (), (), (), frozenset())
    other = plain._replace(mark=Mark("old-test", "high", None, "k"))
    wrong = plain._replace(mark=Mark(TEST.id, "high", None, key_of("medium")))
    harder = plain._replace(mark=Mark(TEST.id, None, "harder", "k"))
    good = lane_in("medium")
    found = sort_lanes([plain, other, good, plain, other, wrong, harder], TEST)
    expect_equal(found.arms, {"high": [], "medium": [good]})
    expect_equal((found.excluded, found.invalid, found.unmarked), ({"harder": 1}, 1, 2))


def test_a_launch_without_a_line_counts_from_the_start_of_the_test() -> None:
    test = TEST._replace(started_at="2027-01-01T20:44:11.000Z")
    times = ("2027-01-01T20:44:10.999Z", "2027-01-01T20:44:11.000Z", "2027-01-02T00:00:00.000Z")
    found = sort_lanes([Lane(at, None, (), (), (), frozenset()) for at in times], test)
    expect_equal(found.unmarked, 2)
    text = render(found, test, {})
    expect_in("; 2 other agent threads without a test line", text)
    expect_in("a test line (the test started at 2027-01-01T20:44:11.000Z)", text)
    expect_in("A lane that never opens a PR is in neither the accepted rate nor the saving.", text)


def test_a_lane_keeps_its_arm_when_its_route_changes() -> None:
    lanes = [
        lane_in("medium", "merged", "open", routes=(MEDIUM, HIGH), pr=1),
        lane_in("medium", "closed", routes=(HIGH,), pr=2),
        lane_in("medium", "open", routes=(HIGH,)),
        lane_in("medium"),
    ]
    got = count_arm("medium", lanes, TEST.model, {})
    expect_equal((got.lanes, got.off_route, got.changed, got.runs), (4, 2, 1, 4))
    expect_equal((got.delivered, got.merged, got.closed, got.open), (2, 1, 1, 2))


def test_lanes_that_share_prs_are_one_delivery() -> None:
    lanes = [
        lane_in("medium", "merged", pr=1),
        lane_in("medium", "merged", pr=2),
        lane_in("medium", first=1, second=2),
        lane_in("medium", "open", pr=3),
        lane_in("medium", "merged", pr=4),
    ]
    expect_equal(count_arm("medium", lanes, TEST.model, {}).delivered, 2)


@pytest.mark.parametrize(
    ("merged", "closed", "first"),
    [(7, 3, "STOP"), (8, 2, "COLLECTING"), (0, 9, "COLLECTING"), (0, 10, "STOP")],
)
def test_the_stop_rule(merged: int, closed: int, first: str) -> None:
    lanes = [lane_in("medium", *["merged"] * merged, *["closed"] * closed)]
    expect_equal(_verdict([], lanes).split(":")[0], first)


def test_the_stop_line_asks_for_a_comparison_first() -> None:
    line = _verdict([], [lane_in("medium", *["closed"] * 10)])
    expect_in("Compare medium with high before you set `status: stopped`", line)


def test_the_stop_line_shows_both_arms() -> None:
    poor = lane_in("medium", *["merged"] * 7, *["closed"] * 3)
    line = _verdict([lane_in("high", *["merged"] * 6, *["closed"] * 4)], [poor])
    expect_in("medium merged 7 of 10 decided PRs, under the 80% floor. high merged 6 of 10.", line)


@pytest.mark.parametrize(("closed", "first"), [(9, "COLLECTING"), (10, "STOP")])
def test_a_raised_limit_restarts_the_test_and_then_holds_again(closed: int, first: str) -> None:
    medium = count_arm(
        "medium", [lane_in("medium", *["merged"] * 10, *["closed"] * closed)], TEST.model, {}
    )
    high = count_arm("high", [], TEST.model, {})
    expect_equal(verdict(high, medium, TEST._replace(stop_after=20)).split(":")[0], first)


def test_a_poor_control_does_not_stop_the_test() -> None:
    expect_in("COLLECTING", _verdict([lane_in("high", *["closed"] * 10)], []))


@pytest.mark.parametrize(
    ("lanes", "each", "first"),
    [(10, 3, "READY"), (9, 4, "COLLECTING"), (14, 2, "COLLECTING"), (15, 2, "READY")],
)
def test_both_floors_hold_for_both_arms(lanes: int, each: int, first: str) -> None:
    large = [lane_in("high", *["merged"] * 3, pr=n) for n in range(10)]
    found = [lane_in("medium", *["merged"] * each, pr=n) for n in range(lanes)]
    expect_equal(_verdict(large, found).split(":")[0], first)
    expect_in("COLLECTING", _verdict([], found))


def test_a_ready_test_goes_to_the_owner_of_the_route_rule() -> None:
    lanes = {
        effort: [lane_in(effort, *["merged"] * 3, pr=n) for n in range(10)] for effort in TEST.arms
    }
    expect_in("ask June for a ruling", _verdict(lanes["high"], lanes["medium"]))


def test_the_state_names_only_the_arm_that_needs_more() -> None:
    large = [lane_in("high", *["merged"] * 3, pr=n) for n in range(10)]
    text = _verdict(large, [lane_in("medium", "merged", pr=1)])
    expect_equal(text, "COLLECTING: medium has 1 of 30 decided PRs and 1 of 10 deliveries.")


def test_spend_has_a_low_and_a_high_price() -> None:
    million = 1_000_000
    usage = read_usage(
        answer(
            ["s", TEST.model, 9, million, million, million, million],
            ["s", "claude-haiku-5-5", 1, million, 0, 0, 0],
            ["fallback", "gpt-6.2-sol", 1, million, million, million, million],
        ),
        TEST,
    )
    low, high = usage["s"]
    expect_equal((round(low, 6), round(high, 6)), (29.3, 32.3))
    low, high = usage["fallback"]
    expect_equal((round(low, 6), round(high, 6)), (14.6, 14.6))


def test_the_report_shows_spend_per_merged_pr_and_no_private_id() -> None:
    harder = Lane("2027-01-01", Mark(TEST.id, None, "harder", "k"), (), (), (), frozenset())
    lanes = [lane_in("medium", "merged", "merged", sessions=("private-1", "private-2")), harder]
    found = sort_lanes(lanes, TEST)
    text = render(found, TEST, {"private-1": (10.0, 20.0)})
    expect_in("| 2 of 2 | 0 | 0 | 10.00 to 20.00 | 1 | 5.00 to 10.00 |", text)
    expect_in("| high | 0 | 0 | 0 | 0 | 0 | 0 of 0 | 0 | 0 | unknown | 0 | unknown |", text)
    expect_in("Left out: harder 1; 0 other", text)
    expect_not_in("private", text)
    expect_not_in(key_of("medium"), text)


def _rule(high: list[Lane], medium: list[Lane], usage: dict[str, tuple[float, float]]) -> str:
    return render(sort_lanes([*high, *medium], TEST), TEST, usage).split("\n\n")[1]


def _lanes(effort: str, count: int = 30, state: str = "merged", start: int = 0) -> list[Lane]:
    return [
        lane_in(effort, state, sessions=(f"{effort}-{n}",), pr=n)
        for n in range(start, start + count)
    ]


def _prices(high: float, medium: float) -> dict[str, tuple[float, float]]:
    each = {"high": high, "medium": medium}
    return {f"{effort}-{n}": (usd, usd) for effort, usd in each.items() for n in range(31)}


def test_the_switch_rule_holds_with_enough_runs_and_saving() -> None:
    expect_equal(
        _rule(_lanes("high"), _lanes("medium"), _prices(20, 15)),
        "**June's switch rule** holds. Measured: the accepted rate drops by 0.00 points, "
        "the saving is at least 25.00%. This report changes no route.",
    )


def test_a_higher_accepted_rate_is_a_rise() -> None:
    high = [*_lanes("high", 29), *_lanes("high", 1, "closed", 29)]
    text = _rule(high, _lanes("medium"), _prices(20, 5))
    expect_in("holds. Measured: the accepted rate rises by 3.33 points, ", text)


@pytest.mark.parametrize(
    ("medium", "prices", "reason"),
    [
        (_lanes("medium", 29), (20, 15), "29 of 30 runs at medium. "),
        (_lanes("medium"), (20, 15.01), "the saving is too small. "),
        (
            [*_lanes("medium"), *_lanes("medium", 1, "closed", 30)],
            (20, 5),
            "the accepted rate drops too much. ",
        ),
        (
            [*_lanes("medium"), *_lanes("medium", 1, "rescued", 30)],
            (20, 5),
            "the accepted rate drops too much. ",
        ),
        ([lane_in("medium", *["merged"] * 30, sessions=("medium-0",), pr=1)], (20, 5), "1 of 30"),
    ],
    ids=["runs", "cost", "rate", "rescued", "prs are not runs"],
)
def test_one_missing_part_keeps_the_switch_rule_open(
    medium: list[Lane], prices: tuple[float, float], reason: str
) -> None:
    expect_in(f"not shown to hold: {reason}", _rule(_lanes("high"), medium, _prices(*prices)))


def test_the_saving_compares_the_high_price_with_the_low_price() -> None:
    prices = {**_prices(20, 5), **{f"medium-{n}": (5.0, 16.0) for n in range(30)}}
    text = _rule(_lanes("high"), _lanes("medium"), prices)
    expect_in("the saving is too small. ", text)
    expect_in("the saving is at least 20.00%", text)
    prices = {**_prices(20, 5), **{f"high-{n}": (6.0, 20.0) for n in range(30)}}
    expect_in("at least 16.67%", _rule(_lanes("high"), _lanes("medium"), prices))


@pytest.mark.parametrize("missing", [None, (0.0, 0.0)], ids=["no session", "no tokens"])
@pytest.mark.parametrize("effort", ["high", "medium"])
def test_an_unknown_spend_never_meets_the_switch_rule(
    effort: str, missing: tuple[float, float] | None
) -> None:
    prices = _prices(20, 5)
    if missing is None:
        del prices[f"{effort}-7"]
    else:
        prices[f"{effort}-7"] = missing
    text = _rule(_lanes("high"), _lanes("medium"), prices)
    expect_in(f"not shown to hold: the spend is unknown for 1 of 30 runs at {effort}. ", text)
    expect_not_in("saving", text)


def test_a_run_without_a_session_has_an_unknown_spend() -> None:
    plain = [lane_in("medium", "merged", pr=n) for n in range(30)]
    expect_in(
        "the spend is unknown for 30 of 30 runs at medium",
        _rule(_lanes("high"), plain, _prices(20, 5)),
    )
    helped = [*_lanes("medium"), lane_in("medium", routes=(MEDIUM,), pr=0)]
    expect_in(
        "the spend is unknown for 1 of 30 runs at medium",
        _rule(_lanes("high"), helped, _prices(20, 5)),
    )


def test_lanes_that_share_a_pr_are_one_run_with_the_spend_of_both() -> None:
    pair = [
        lane_in("medium", "merged", sessions=("medium-0",), pr=1),
        lane_in("medium", "rescued", sessions=("medium-1",), first=1, second=2),
    ]
    (run,) = count_arm("medium", pair, TEST.model, _prices(20, 5)).level.runs
    expect_equal((run.merged, run.closed), (1, 1))
    expect_equal((run.spend_low_usd, run.spend_high_usd), (10, 10))


def test_a_log_without_any_tokens_is_an_unknown_spend() -> None:
    text = _rule(_lanes("high"), _lanes("medium"), _prices(0, 0))
    expect_in("unknown for 30 of 30 runs at high; the spend is unknown for 30", text)


def test_an_unknown_model_or_a_cut_answer_is_refused() -> None:
    with pytest.raises(ValueError, match="no list price for new-model"):
        read_usage(answer(["s", "new-model", 1, 1, 1, 1, 1]), TEST)
    row: list[Json] = ["s", TEST.model, 1, 1, 1, 1, 1]
    with pytest.raises(ValueError, match="the query limit cut it"):
        read_usage(answer(*[row] * 5000), TEST)


@pytest.mark.parametrize("text", ["[]", "null", '{"result": "[]"}', '{"error": "x"}'])
def test_a_usage_file_without_an_answer_is_refused(text: str) -> None:
    with pytest.raises(TypeError, match="does not hold the answer"):
        read_usage(text, TEST)


@pytest.mark.parametrize(
    "part",
    [
        *(f"sum({name}_tokens) AS {name}" for name in TOKENS),
        "session_id IN {sessions:Array(String)}",
        "ts >= {since:DateTime64(3, 'UTC')}",
        "account != ''",
        "LIMIT 1 BY file",
        "GROUP BY session_id, model ",
        f"LIMIT {QUERY_LIMIT}\n",
    ],
)
def test_the_query_counts_each_live_request_once(part: str) -> None:
    expect_in(part, USAGE_QUERY)


def test_the_query_names_each_session_once() -> None:
    lanes = [
        lane_in("medium", sessions=("b", "a")),
        lane_in("high", sessions=("b",))._replace(created_at="2027-01-01T00:00:00.000Z"),
    ]
    call = usage_call(sort_lanes(lanes, TEST)) or {}
    wanted = {"sessions": ["a", "b"], "since": "2027-01-01 00:00:00.000"}
    expect(call["params"] == wanted, f"the query has other parameters: {call['params']}")
    expect_equal(usage_call(sort_lanes([lane_in("high")], TEST)), None)
