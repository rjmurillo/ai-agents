"""The frontier names a pair as better only when the committed deliveries show it."""

from __future__ import annotations

import csv
import io
import json
import shutil
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.factory.model_frontier import ROUTER, build, fill, main, points
from scripts.factory.model_frontier_chart import draw
from scripts.factory.model_frontier_pairs import Pair, cost_interval, dominates, doubt, pairs
from scripts.factory.model_frontier_report import (
    COLUMNS,
    Route,
    coverage_table,
    no_outcome_table,
    pairs_csv,
    read_routes,
    result_table,
    route_row,
    route_table,
    scope_table,
    verdict,
)
from scripts.factory.model_frontier_rows import FIELDS, load
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

OPUS, MEDIUM = "claude-opus-5-6", "Opus 5.6 / medium"
MERGE = "verified_merge_at_delivered_head"
WINDOWS = {"current": "now", "earlier": "then"}
START, END = "<!-- frontier:start -->", "<!-- frontier:end -->"
MARKERS = f"<!-- verdict:start -->\n<!-- verdict:end -->\n{START}\n{END}"
NO_SPEND: JsonObject = {"spend_low_usd": None, "spend_high_usd": None}


def _row(**changes: Json) -> JsonObject:
    row: JsonObject = {
        "window": "current",
        "model": OPUS,
        "effort": "high",
        "status": "counted",
        "task_class": "worker",
        "led_by": [],
        "threads": 1,
        "runs": 2,
        "merged": 1,
        "closed": 0,
        "open": 0,
        "public_prs": [],
        "spend_low_usd": 10.0,
        "spend_high_usd": 10.0,
        "advisor_usd": 0.0,
        "codex_usd": None,
        **changes,
    }
    prs = row["merged"] or row["closed"] or row["open"]
    return {"scope": "private" if prs else "none", **row}


def _pairs(*rows: JsonObject) -> list[Pair]:
    return pairs(load("\n".join(json.dumps(row) for row in rows)))


def _large(cost: float, effort: str = "high", spread: float = 0) -> list[JsonObject]:
    # 10 deliveries with 3 merged PRs each pass both floors.
    prices = [cost * 3 * share for share in (1 - spread, 1 + spread)] * 5
    return [
        _row(merged=3, effort=effort, spend_low_usd=price, spend_high_usd=price) for price in prices
    ]


def _failed(cost: float) -> JsonObject:
    prices: JsonObject = {"spend_low_usd": cost, "spend_high_usd": cost}
    return _row(merged=2, closed=1, effort="low", **prices)


def _cells(table: str) -> list[list[str]]:
    return [line.strip("| ").split(" | ") for line in table.splitlines()[2:]]


def _route(name: str = "worker", effort: str = "high", outcome: str = MERGE) -> Route:
    return Route(name, OPUS, effort, outcome, "5")


def _root(tmp_path: Path, text: str = "") -> Path:
    root = tmp_path / "router"
    (root / "frontier").mkdir(parents=True)
    source = ROUTER / "frontier/deliveries.jsonl"
    rows = text or source.read_text(encoding="utf-8")
    (root / "frontier/deliveries.jsonl").write_text(rows, encoding="utf-8")
    shutil.copy(ROUTER / "router.yaml", root)
    (root / "FRONTIER.md").write_text(f"before\n{MARKERS}\nafter\n", encoding="utf-8")
    return root


def test_a_pair_adds_its_deliveries_and_divides_by_the_merged_prs() -> None:
    (pair,) = _pairs(
        _row(merged=3, closed=1, spend_low_usd=20, spend_high_usd=40),
        _row(merged=1, spend_low_usd=20, spend_high_usd=40),
    )
    expect_equal((pair.merged, pair.decided, pair.rate), (4, 5, 0.8))
    expect_equal((pair.low, pair.high), (10.0, 20.0))


def test_spend_with_no_pr_stays_out_of_the_cost_and_in_its_own_column() -> None:
    found = _pairs(_row(), _row(status="no_pr", merged=0, spend_low_usd=5, spend_high_usd=5))
    expect_equal((found[0].high, found[0].rate), (10.0, 1.0))
    expect_in("| **10.00** | sample too small | 15.00 |", result_table(found))


def test_a_mixed_route_gives_its_pairs_their_runs_but_no_result() -> None:
    leads: Json = [[OPUS, "high", 3], ["gpt-6.3-astra", "low", 1]]
    mixed = _row(model="mixed", effort="mixed", status="mixed_route", runs=4, led_by=leads)
    found = _pairs(_row(), mixed)
    expect_equal(
        [(p.effort, p.merged, len(p.mixed)) for p in found], [("high", 1, 1), ("low", 0, 1)]
    )
    expect_equal(
        _cells(no_outcome_table(found)),
        [
            [
                "Current",
                "GPT-6.3-astra / low",
                "0",
                "1",
                "not separable",
                "More than one model or thinking level led the work",
            ]
        ],
    )


def test_windows_do_not_share_a_pair_or_a_frontier() -> None:
    cheap = _row(window="earlier", spend_low_usd=1, spend_high_usd=1)
    expect_equal([p.frontier for p in points(_pairs(_row(), cheap))], [True, True])


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ((10, 10, 0), (20, 20, 0), True),
        ((20, 20, 0), (10, 10, 0), False),
        ((10, 10, 0), (10, 10, 0), False),
        ((10, 10, 0), (10, 10, 1), True),
        ((10, 10, 1), (20, 20, 0), False),
        ((5, 15, 0), (14, 30, 0), False),
        ((5, 15, 0), (15, 30, 0), True),
    ],
    ids=["cheaper", "dearer", "tie", "better rate", "trade-off", "ranges overlap", "ranges touch"],
)
def test_dominance_needs_the_full_price_range(
    a: tuple[float, float, int], b: tuple[float, float, int], *, expected: bool
) -> None:
    def pair(low: float, high: float, closed: int) -> Pair:
        return _pairs(_row(spend_low_usd=low, spend_high_usd=high, closed=closed))[0]

    expect_equal(dominates(pair(*a), pair(*b)), expected)


@pytest.mark.parametrize(
    ("rows", "small"),
    [
        (_large(1), False),
        ([*_large(1)[:9], _row(merged=2)], True),
        ([_row(merged=4) for _ in range(9)], True),
        ([_row(merged=10, closed=20)] * 10, False),
    ],
    ids=["30 PRs in 10", "29 PRs in 10", "36 PRs in 9", "closed PRs count"],
)
def test_a_sample_is_small_below_either_floor(rows: list[JsonObject], *, small: bool) -> None:
    expect_equal(_pairs(*rows)[0].small_sample, small)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ([_row()], "small sample"),
        (_large(20), "no other large sample"),
        ([*_large(20), _row(effort="low", spend_low_usd=1, spend_high_usd=1)], "only small"),
        ([*_large(20), *_large(1, "low")], ""),
        ([*_large(20, spread=0.5), *_large(19, "low", spread=0.5)], "cost intervals overlap"),
        ([*_large(20, spread=0.5), *_large(19, "low", spread=0.5), *_large(1, "medium")], ""),
        ([*_large(19, spread=0.5), *_large(20, "low", spread=0.5)], "cost and rate intervals"),
        ([*_large(1), *_large(20, "low")], ""),
        ([*_large(20), *[{**row, "window": "earlier"} for row in _large(20)]], "no other"),
        ([*_large(20), *_large(1, "low")[1:], _failed(1)], "cost and rate intervals"),
        ([*_large(20), *[_failed(1)] * 10], ""),
    ],
    ids=[
        "small",
        "alone",
        "a small pair is better",
        "a large pair is far better",
        "a large pair is a little better",
        "one of two better large pairs is far better",
        "a little better than a large pair",
        "far better than a large pair",
        "another window does not count",
        "one closed PR decides the rate",
        "a far better rate",
    ],
)
def test_a_position_is_firm_only_when_large_samples_are_apart(
    rows: list[JsonObject], reason: str
) -> None:
    found = _pairs(*rows)
    pair = next(p for p in found if p.effort == "high")
    got = doubt(pair, found)
    expect(got.startswith(reason) and bool(got) == bool(reason), f"{got!r} is not {reason!r}")


def test_the_chart_says_why_a_large_sample_is_provisional() -> None:
    thin = _pairs(*_large(20), _row(effort="medium", spend_low_usd=1, spend_high_usd=1))
    large = _pairs(*_large(20), *_large(1, effort="medium"))
    expect_in("$20.00 (only small samples dominate it)", draw(points(thin), WINDOWS))
    expect_in("$1.00 (provisional)", draw(points(thin), WINDOWS))
    expect_not_in("(provisional)", draw(points(large), WINDOWS))


def test_a_route_row_gives_the_position_the_class_and_the_better_pairs() -> None:
    other = _row(effort="medium", task_class="other", spend_low_usd=1, spend_high_usd=1)
    found = _pairs(*_large(20), {**_large(20)[0], "task_class": "other"}, other)
    row = route_row(_route("worker_harder"), found)
    expect_equal(
        row[2:],
        (
            "Dominated, provisional: only small samples dominate it",
            "33 of 33, current",
            30,
            "20.00",
            "5",
            f"{MEDIUM} (1 merged)",
        ),
    )
    text = verdict([_route(), _route("judge", outcome="x")], found)
    expect_in(f"by {MEDIUM} (provisional: only small samples dominate it).", text)
    expect_in("- **Frontier, earlier window.** None.", text)
    expect_in("- **Routes not measured.** `judge`.", text)


@pytest.mark.parametrize(
    ("route", "position", "cost"),
    [
        (_route(), "No accepted outcome", "undefined"),
        (_route(effort="low"), "Not measured: no counted delivery used it", ""),
        (_route(outcome="x"), "Not measured: `x` is not a merged PR", ""),
    ],
    ids=["zero merges", "no PR", "other outcome"],
)
def test_a_route_row_says_what_is_missing(route: Route, position: str, cost: str) -> None:
    found = _pairs(_row(merged=0, closed=2), _row(effort="low", status="no_pr", merged=0))
    row = route_row(route, found)
    expect_equal((row[2], row[5]), (position, cost))
    expect_not_in("**Dominated current routes.** `", verdict([route], found))


def test_every_current_route_gets_one_row() -> None:
    config = yaml.safe_load((ROUTER / "router.yaml").read_text(encoding="utf-8"))
    document = (ROUTER / "FRONTIER.md").read_text(encoding="utf-8")
    for name in config["routes"]:
        expect_equal(document.count(f"| `{name}` |"), 1)
    expect_equal(route_table(read_routes(config), []).count("Not measured"), len(config["routes"]))


def test_a_pair_with_zero_merged_prs_has_no_price_and_no_point() -> None:
    found = _pairs(_row(merged=0, closed=2))
    expect_equal(
        (points(found), _cells(result_table(found)), _cells(scope_table(found))), ([], [], [])
    )
    expect_equal(
        _cells(no_outcome_table(found)),
        [["Current", "Opus 5.6 / high", "2", "0", "10.00", "No decided PR merged"]],
    )


def test_an_unknown_spend_shows_beside_the_known_spend() -> None:
    known = _row(status="no_pr", merged=0)
    gap = _row(status="partial_usage", merged=0, **NO_SPEND)
    for rows, cell in (((known, gap), "10.00 and 1 unknown"), ((gap,), "unknown")):
        expect_equal(_cells(no_outcome_table(_pairs(*rows)))[0][4], cell)


def test_the_coverage_adds_every_count_by_window_and_group() -> None:
    rows = [
        _row(closed=2, open=3),
        _row(),
        _row(window="earlier", status="partial_usage", **NO_SPEND),
    ]
    first, second = _cells(coverage_table(load("\n".join(map(json.dumps, rows)))))
    expect_equal((first[0], first[2:]), ("Current", ["2", "4", "2", "2", "3", "20.00"]))
    expect_equal((second[0], second[2:]), ("Earlier", ["1", "2", "1", "0", "0", "unknown"]))


def test_the_repository_table_splits_a_pair_and_marks_a_small_part() -> None:
    both = _row(scope="mixed", public_prs=[8], merged=2, closed=1)
    found = _pairs(*_large(20), both, _row(window="earlier"))
    expect_equal(
        [row[1:] for row in _cells(scope_table(found))],
        [["private", "10", "30", "20.00", "large"], ["both", "1", "2", "5.00", "small"]],
    )


def test_the_dataset_leaves_an_unknown_value_empty() -> None:
    text = pairs_csv(
        _pairs(
            _row(merged=0, closed=2),
            _row(effort="low", status="partial_usage", merged=0, **NO_SPEND),
        )
    )
    rows = {row["thinking_level"]: row for row in csv.DictReader(io.StringIO(text))}
    expect_equal(tuple(rows["high"]), COLUMNS)
    closed, partial = rows["high"], rows["low"]
    expect_equal((closed["success_rate"], closed["cost_per_accepted_high_usd"]), ("0.0000", ""))
    expect_equal((closed["spend_high_usd"], closed["position"]), ("10.0000", "no outcome"))
    expect_equal((partial["success_rate"], partial["other_spend_high_usd"]), ("", ""))
    expect_equal(partial["other_deliveries_unknown_spend"], "1")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"thread_id": "x"}, "thread_id"),
        ({"window": "later"}, "window must be one of"),
        ({"status": "ok"}, "status must be one of"),
        ({"scope": "a private name"}, "scope must be one of"),
        ({"model": ""}, "model must be one of"),
        ({"model": "gpt-secret-repository"}, "model must be one of"),
        ({"effort": "a private name"}, "effort must be one of"),
        ({"task_class": "a private name"}, "task_class must be one of"),
        ({"led_by": [[OPUS, "high"]]}, "led_by must be a list of"),
        ({"led_by": [["gpt-secret-repository", "high", 1]]}, "led_by must be a list of"),
        ({"led_by": [[OPUS, "a private name", 1]]}, "led_by must be a list of"),
        ({"led_by": [[OPUS, "high", 2]]}, "be empty on other rows"),
        ({"status": "mixed_route"}, "led_by must split the runs"),
        ({"public_prs": [8]}, "public_prs must list each PR"),
        ({"scope": "public"}, "public_prs must list each PR"),
        ({"scope": "mixed", "public_prs": [8]}, "public_prs must list each PR"),
        ({"scope": "none"}, "the scope is none only"),
        ({"model": "mixed"}, "the model is mixed only"),
        ({"status": "no_pr"}, "a no_pr row needs a spend and no PR"),
        ({"status": "no_pr", "merged": 0, **NO_SPEND}, "a no_pr row needs a spend"),
        ({"spend_low_usd": 0}, "a counted row needs prices above 0"),
        ({"runs": -1}, "runs must be a count"),
        ({"merged": True}, "merged must be a count"),
        ({"advisor_usd": -1}, "advisor_usd must be null or a price"),
        ({"codex_usd": "1"}, "codex_usd must be null or a price"),
        ({"spend_low_usd": float("nan")}, "spend_low_usd must be null or a price"),
        ({"public_prs": ["8"]}, "public_prs must be a list"),
        ({"public_prs": [8, 8]}, "a list of different PR numbers"),
        ({"spend_low_usd": 11}, "are not a range"),
        ({"spend_low_usd": None}, "are not a range"),
        (NO_SPEND, "a counted row needs prices"),
        ({"merged": 0}, "and a merged or closed PR"),
    ],
)
def test_a_row_that_does_not_fit_is_an_error_with_its_line(
    change: JsonObject, message: str
) -> None:
    with pytest.raises(ValueError, match="line 2: ") as caught:
        _pairs(_row(), _row(**change))
    expect_in(message, str(caught.value))


def test_a_missing_field_a_second_use_of_a_pr_and_an_empty_file_are_errors() -> None:
    short = _row()
    del short["runs"]
    shared = _row(scope="public", public_prs=[7])
    for rows, message in (
        ((short,), "line 1: fields that do not fit: \\['runs'\\]"),
        ((shared, shared), "line 2: PR 7 is also on line 1"),
        ((), "no rows"),
    ):
        with pytest.raises(ValueError, match=message):
            _pairs(*rows)
    with pytest.raises(ValueError, match="the row is not an object"):
        load("[]")


def test_the_committed_rows_hold_no_private_identity() -> None:
    lines = (ROUTER / "frontier/deliveries.jsonl").read_text(encoding="utf-8").splitlines()
    for row in map(json.loads, lines):
        expect_equal(row.keys(), FIELDS.keys())
        expect(row["scope"] in {"public", "mixed"} or not row["public_prs"], f"PRs on {row}")


def test_the_committed_outputs_are_current() -> None:
    expect_equal(main(["--check"]), 0)


@pytest.mark.parametrize("document", ["", START, f"{START}{START}{END}", f"{END}{START}"])
def test_the_document_needs_both_markers_in_order(document: str) -> None:
    with pytest.raises(ValueError, match="frontier:"):
        fill(document, "frontier", "x")


def test_the_chart_labels_every_point_of_the_dataset() -> None:
    chart = build(ROUTER)[ROUTER / "frontier/frontier.svg"]
    rows = csv.DictReader((ROUTER / "frontier/pairs.csv").read_text(encoding="utf-8").splitlines())
    with_point = [row for row in rows if row["position"] != "no outcome"]
    expect_equal(chart.count(" PRs, $"), len(with_point))


def test_the_cost_interval_needs_five_deliveries_and_grows_with_their_spread() -> None:
    def pair(*costs: float) -> Pair:
        return _pairs(*(_row(spend_low_usd=c, spend_high_usd=c) for c in costs))[0]

    expect_equal(cost_interval(pair(1, 2, 3, 4)), None)
    expect_equal(cost_interval(pair(2, 2, 2, 2, 2)), (2.0, 2.0))
    spread = cost_interval(pair(1, 2, 3, 4, 5)) or ()
    expect_equal([round(end, 2) for end in spread], [1.88, 4.78])


def test_the_command_writes_then_checks_then_finds_a_stale_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _root(tmp_path)
    expect_equal(main(["--check", "--root", str(root)]), 1)
    expect(not (root / "frontier/pairs.csv").exists(), "--check wrote a file")
    expect_in("commit the result", capsys.readouterr().err)
    expect_equal(main(["--root", str(root)]), 0)
    expect_equal(capsys.readouterr().out.count("wrote: "), 3)
    expect_equal(main(["--check", "--root", str(root)]), 0)
    text = (root / "FRONTIER.md").read_text(encoding="utf-8")
    expect(text.startswith("before\n") and text.endswith("\nafter\n"), "the prose changed")
    (root / "FRONTIER.md").write_bytes(text.replace("\n", "\r\n").encode())
    expect_equal(main(["--check", "--root", str(root)]), 1)
    expect_equal(main(["--root", str(root)]), 0)
    expect_equal(main(["--check", "--root", str(root)]), 0)
    (root / "frontier/pairs.csv").write_text("old", encoding="utf-8")
    expect_equal(main(["--check", "--root", str(root)]), 1)


def test_the_command_reports_an_input_that_does_not_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(main(["--root", str(_root(tmp_path, "{"))]), 2)
    expect_in("deliveries.jsonl: line 1: ", capsys.readouterr().err)
    expect_equal(main(["--root", str(tmp_path / "absent")]), 2)
    expect_in("FileNotFoundError", capsys.readouterr().err)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("routes: [", "line 1, column 10"),
        ("[]", "router.yaml: the file is not a mapping"),
        ("policy: {tiers: {}}\nroutes: []", "router.yaml: AttributeError"),
        ("policy: {tiers: {}}", "router.yaml: KeyError('routes')"),
    ],
    ids=["not YAML", "a list", "routes is a list", "no routes"],
)
def test_the_command_names_the_router_file_that_does_not_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str, message: str
) -> None:
    root = _root(tmp_path)
    (root / "router.yaml").write_text(text, encoding="utf-8")
    expect_equal(main(["--root", str(root)]), 2)
    expect_in(message, capsys.readouterr().err)


def test_the_command_names_the_document_without_markers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _root(tmp_path)
    (root / "FRONTIER.md").write_text("no markers", encoding="utf-8")
    expect_equal(main(["--root", str(root)]), 2)
    expect_in("FRONTIER.md: the document needs one <!-- verdict:start -->", capsys.readouterr().err)
