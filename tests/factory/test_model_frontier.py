"""The frontier names a pair as better only when the committed deliveries show it."""

from __future__ import annotations

import csv
import io
import json
import shutil
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.factory.model_frontier import END, ROUTER, START, build, fill, main, points
from scripts.factory.model_frontier_chart import LEFT, RIGHT, Point, draw, label_boxes, scale
from scripts.factory.model_frontier_pairs import Pair, cost_interval, dominates, firm, pairs, wilson
from scripts.factory.model_frontier_report import (
    pairs_csv,
    result_table,
    route_table,
    route_verdict,
)
from scripts.factory.model_frontier_rows import FIELDS, load
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

OPUS, MEDIUM = "claude-opus-5-6", "Opus 5.6 / medium"
MERGE = "verified_merge_at_delivered_head"
WINDOWS = {"current": "now", "earlier": "then"}


def _row(**changes: Json) -> JsonObject:
    row: JsonObject = {
        "window": "current",
        "model": OPUS,
        "effort": "high",
        "status": "counted",
        "scope": "public",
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
    }
    return {**row, **changes}


def _pairs(*rows: JsonObject) -> list[Pair]:
    return pairs(load("\n".join(json.dumps(row) for row in rows)))


def _large(cost: float, effort: str = "high") -> list[JsonObject]:
    # 10 deliveries with 3 merged PRs each pass both floors.
    price = cost * 3
    row = _row(merged=3, effort=effort, spend_low_usd=price, spend_high_usd=price)
    return [row] * 10


def _root(tmp_path: Path, text: str = "") -> Path:
    root = tmp_path / "router"
    (root / "frontier").mkdir(parents=True)
    source = ROUTER / "frontier/deliveries.jsonl"
    rows = text or source.read_text(encoding="utf-8")
    (root / "frontier/deliveries.jsonl").write_text(rows, encoding="utf-8")
    shutil.copy(ROUTER / "router.yaml", root)
    (root / "FRONTIER.md").write_text(f"before\n{START}\n{END}\nafter\n", encoding="utf-8")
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


def test_a_mixed_route_gives_no_pair_its_result() -> None:
    expect_equal(_pairs(_row(status="mixed_route")), [])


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
    expect_equal(_pairs(*rows)[0].provisional, small)


def test_a_small_sample_cannot_firmly_dominate_a_large_one() -> None:
    thin = _pairs(*_large(20), _row(effort="medium", spend_low_usd=1, spend_high_usd=1))
    large = _pairs(*_large(20), *_large(1, effort="medium"))
    route: JsonObject = {"model": OPUS, "effort": "high", "acceptable_outcome": MERGE}
    cheaper = "30 merged PRs in the current window. Cheaper: " + MEDIUM
    expect_equal([firm(found[-1], found) for found in (thin, large)], [False, True])
    expect_equal(route_verdict(route, thin), f"Dominated, provisional, {cheaper} (1 merged).")
    expect_equal(route_verdict(route, large), f"Dominated, {cheaper} (30 merged).")
    expect_in("dominated by small samples only", draw(points(thin), WINDOWS))
    expect_not_in("dominated by small samples only", draw(points(large), WINDOWS))


def test_a_route_verdict_names_what_was_not_measured() -> None:
    found = _pairs(*_large(20), _row(effort="medium", status="no_pr", merged=0))
    route: JsonObject = {"model": OPUS, "effort": "high", "acceptable_outcome": MERGE}
    expected = "On the frontier, 30 merged PRs in the current window."
    expect_equal(route_verdict(route, found), expected)
    expect_in("No counted delivery", route_verdict({**route, "effort": "medium"}, found))
    expect_in("not a merged PR", route_verdict({**route, "acceptable_outcome": "x"}, found))


def test_every_current_route_gets_one_verdict() -> None:
    config = yaml.safe_load((ROUTER / "router.yaml").read_text(encoding="utf-8"))
    document = (ROUTER / "FRONTIER.md").read_text(encoding="utf-8")
    for name in config["routes"]:
        expect_equal(document.count(f"| `{name}` |"), 1)
    expect_equal(route_table(config, []).count("Not measured."), len(config["routes"]))


def test_the_dataset_leaves_an_unknown_value_empty() -> None:
    unknown = {"spend_low_usd": None, "spend_high_usd": None}
    text = pairs_csv(
        _pairs(
            _row(merged=0, closed=2),
            _row(effort="low", status="partial_usage", merged=0, **unknown),
        )
    )
    rows = {row["thinking_level"]: row for row in csv.DictReader(io.StringIO(text))}
    closed, partial = rows["high"], rows["low"]
    expect_equal((closed["success_rate"], closed["cost_per_accepted_high_usd"]), ("0.0000", ""))
    expect_equal((closed["spend_high_usd"], closed["position"]), ("10.0000", "no outcome"))
    expect_equal((partial["success_rate"], partial["other_spend_high_usd"]), ("", ""))
    expect_equal(partial["other_deliveries_unknown_spend"], "1")


def test_the_rate_interval_stays_inside_zero_and_one() -> None:
    expect_equal(tuple(round(v, 3) for v in wilson(8, 10)), (0.49, 0.943))
    expect_equal((wilson(0, 1)[0], wilson(1, 1)[1]), (0.0, 1.0))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"thread_id": "x"}, "thread_id"),
        ({"window": "later"}, "window must be one of"),
        ({"status": "ok"}, "status must be one of"),
        ({"scope": "a private name"}, "scope must be one of"),
        ({"model": ""}, "model must be text"),
        ({"runs": -1}, "runs must be a count"),
        ({"merged": True}, "merged must be a count"),
        ({"advisor_usd": -1}, "advisor_usd must be null or a price"),
        ({"codex_usd": "1"}, "codex_usd must be null or a price"),
        ({"spend_low_usd": float("nan")}, "spend_low_usd must be null or a price"),
        ({"public_prs": ["8"]}, "public_prs must be a list"),
        ({"spend_low_usd": 11}, "are not a range"),
        ({"spend_low_usd": None}, "are not a range"),
        ({"spend_low_usd": None, "spend_high_usd": None}, "a counted row needs a spend"),
        ({"merged": 0}, "a counted row needs a spend and a merged or closed PR"),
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
    for rows, message in (
        ((short,), "line 1: fields that do not fit: \\['runs'\\]"),
        ((_row(public_prs=[7]), _row(public_prs=[7])), "line 2: PR 7 is also on line 1"),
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
        fill(document, "x")


def test_labels_do_not_overlap_and_stay_on_the_page() -> None:
    names = [f"Model {n} / medium" for n in range(6)]
    sample = Point(
        panel="current",
        name="",
        detail="10 of 10 PRs, $1,000.00",
        low=1,
        high=1,
        rate=1,
        frontier=False,
        provisional=True,
        firm=False,
    )
    costs = [0.02, 0.021, 5, 5, 60, 99]
    found = [
        sample._replace(name=name, low=cost, high=cost)
        for name, cost in zip(names, costs, strict=True)
    ]
    boxes = list(label_boxes(found, scale(found)).values())
    expect_equal(len({box.top for box in boxes}), len(found))
    for box in boxes:
        expect(LEFT <= box.left < box.right <= RIGHT, f"{box} leaves the plot")


def test_the_chart_labels_every_point_of_the_dataset() -> None:
    chart = build(ROUTER)[ROUTER / "frontier/frontier.svg"]
    rows = csv.DictReader((ROUTER / "frontier/pairs.csv").read_text(encoding="utf-8").splitlines())
    with_point = [row for row in rows if row["position"] != "no outcome"]
    expect_equal(chart.count(" PRs, $"), len(with_point))


def test_the_chart_escapes_a_name() -> None:
    chart = draw(points(_pairs(_row(model="a<b>&c"))), WINDOWS)
    expect_in("a&lt;b&gt;&amp;c / high", chart)


def test_the_cost_interval_needs_five_deliveries_and_grows_with_their_spread() -> None:
    def pair(*costs: float) -> Pair:
        return _pairs(*(_row(spend_low_usd=c, spend_high_usd=c) for c in costs))[0]

    expect_equal(cost_interval(pair(1, 2, 3, 4)), None)
    expect_equal(cost_interval(pair(2, 2, 2, 2, 2)), (2.0, 2.0))
    spread = cost_interval(pair(1, 2, 3, 4, 5)) or ()
    expect_equal([round(end, 2) for end in spread], [1.88, 4.78])


def test_a_chart_with_no_point_is_an_error() -> None:
    with pytest.raises(ValueError, match="nothing to draw"):
        draw([], WINDOWS)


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
    (root / "frontier/pairs.csv").write_text("old", encoding="utf-8")
    expect_equal(main(["--check", "--root", str(root)]), 1)


def test_the_command_reports_an_input_that_does_not_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(main(["--root", str(_root(tmp_path, "{"))]), 2)
    expect_in("deliveries.jsonl: line 1: ", capsys.readouterr().err)
    expect_equal(main(["--root", str(tmp_path / "absent")]), 2)
    expect_in("FileNotFoundError", capsys.readouterr().err)
