"""Compare the cost and the merge rate of each model and thinking level in the factory.

The input holds one row per delivery: the threads that share pull requests, with their spend.
The outputs are one row per model and thinking level, a Pareto chart, and the generated part
of ``FRONTIER.md``, which owns the method.

Usage:
    python -m scripts.factory.model_frontier          # write the outputs
    python -m scripts.factory.model_frontier --check  # exit 1 when an output is stale
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, cast

import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.model_frontier_chart import Point, draw

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import JsonObject

ROUTER = Path(__file__).resolve().parents[2] / ".project-toolkit/factory/router"
WINDOWS = {
    "current": "2026-12-21 to 2026-12-31",
    "earlier": "2026-11-10 to 2026-12-19",
}
STATUSES = {
    "counted": "One route, complete usage, a merged or closed PR",
    "no_pr": "No PR linked",
    "open_pr": "Only open PRs",
    "took_over_pr": "Continued a PR that existed before the first run",
    "mixed_route": "More than one model or thinking level led the work",
    "partial_usage": "The hub log misses a part of the usage",
    "no_price": "No list price for a model",
}
SCOPES = {"public", "private", "mixed", "none"}
TEXT_FIELDS = ("window", "model", "effort", "status", "scope")
COUNT_FIELDS = ("threads", "runs", "merged", "closed", "open")
SPEND_FIELDS = ("spend_low_usd", "spend_high_usd", "advisor_usd", "codex_usd")
FIELDS = {*TEXT_FIELDS, *COUNT_FIELDS, *SPEND_FIELDS, "public_prs"}
MERGE_OUTCOME = "verified_merge_at_delivered_head"
# Below either floor, one more delivery can change the order, so the cell is provisional.
MIN_DECIDED = 30
MIN_DELIVERIES = 10
MIN_RESAMPLED = 5
RESAMPLES = 2000
Z95 = 1.959964
START, END = "<!-- frontier:start -->", "<!-- frontier:end -->"
REGENERATE = "python -m scripts.factory.model_frontier"


class Delivery(NamedTuple):
    """The threads that share PRs, so their spend cannot be split by PR."""

    window: str
    model: str
    effort: str
    status: str
    scope: str
    runs: int
    merged: int
    closed: int
    open: int
    low: float | None
    high: float | None


class Pair(NamedTuple):
    """One model and thinking level in one window."""

    window: str
    model: str
    effort: str
    counted: list[Delivery]
    rest: list[Delivery]

    @property
    def merged(self) -> int:
        """Count the accepted outcomes."""
        return sum(d.merged for d in self.counted)

    @property
    def closed(self) -> int:
        """Count the PRs that closed without a merge."""
        return sum(d.closed for d in self.counted)

    @property
    def decided(self) -> int:
        """Count the PRs with a final state."""
        return self.merged + self.closed

    @property
    def rate(self) -> float:
        """Divide the merged PRs by the decided PRs."""
        return self.merged / self.decided

    @property
    def low(self) -> float:
        """Price one merged PR at the lowest price that fits the log."""
        return spend(self.counted, "low") / self.merged

    @property
    def high(self) -> float:
        """Price one merged PR at the highest price that fits the log."""
        return spend(self.counted, "high") / self.merged

    @property
    def provisional(self) -> bool:
        """Tell if the sample is too small for a firm position."""
        return self.decided < MIN_DECIDED or len(self.counted) < MIN_DELIVERIES

    @property
    def name(self) -> str:
        """Name the pair for a reader."""
        return label(self.model, self.effort)


def label(model: str, effort: str) -> str:
    """Shorten a model ID and add the thinking level.

    Returns:
        A name such as ``Opus 5.6 / high``.
    """
    family, _, version = model.removeprefix("claude-").partition("-")
    if model.startswith("claude-"):
        return f"{family.title()} {version.replace('-', '.')} / {effort}"
    return f"{model.replace('gpt', 'GPT')} / {effort}"


def spend(deliveries: list[Delivery], side: str) -> float:
    """Add the known spend of some deliveries.

    Returns:
        The sum in USD. An unknown spend adds nothing, so callers must report it apart.
    """
    return sum(getattr(d, side) or 0.0 for d in deliveries)


def parse_row(row: dict[str, Any]) -> Delivery:
    """Check one input row.

    Returns:
        The delivery.

    Raises:
        ValueError: When a field is missing, unknown, or has a value that does not fit.
    """
    if row.keys() != FIELDS:
        raise ValueError(f"fields that do not fit: {sorted(row.keys() ^ FIELDS)}")
    for name in TEXT_FIELDS:
        if not isinstance(row[name], str) or not row[name]:
            raise ValueError(f"{name} must be text, not {row[name]!r}")
    for name, known in (("window", WINDOWS), ("status", STATUSES), ("scope", SCOPES)):
        if row[name] not in known:
            raise ValueError(f"{name} {row[name]!r} is not one of {sorted(known)}")
    for name in COUNT_FIELDS:
        if type(row[name]) is not int or row[name] < 0:
            raise ValueError(f"{name} must be a count, not {row[name]!r}")
    for name in SPEND_FIELDS:
        value = row[name]
        fits = value is None or (type(value) in {int, float} and 0 <= value < math.inf)
        if not fits:
            raise ValueError(f"{name} must be null or a price of 0 or more, not {value!r}")
    prs = row["public_prs"]
    if not isinstance(prs, list) or any(type(pr) is not int for pr in prs):
        raise ValueError(f"public_prs must be a list of PR numbers, not {prs!r}")
    low, high = row["spend_low_usd"], row["spend_high_usd"]
    if (low is None) != (high is None) or (low is not None and low > high):
        raise ValueError(f"spend_low_usd {low!r} and spend_high_usd {high!r} are not a range")
    if row["status"] == "counted" and (low is None or not row["merged"] + row["closed"]):
        raise ValueError("a counted row needs a spend and a merged or closed PR")
    kept = {name: row[name] for name in (*TEXT_FIELDS, *COUNT_FIELDS) if name != "threads"}
    return Delivery(**kept, low=low, high=high)


def load(text: str) -> list[Delivery]:
    """Read the delivery rows.

    Returns:
        The deliveries.

    Raises:
        ValueError: With the line number, when a row does not fit or a PR is in two rows.
    """
    found: list[Delivery] = []
    seen: dict[tuple[str, int], int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("the row is not an object")
            found.append(parse_row(row))
            for pr in row["public_prs"]:
                if first := seen.get((row["window"], pr)):
                    raise ValueError(f"PR {pr} is also on line {first}")
                seen[row["window"], pr] = number
        except ValueError as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    if not found:
        raise ValueError("no rows")
    return found


def pairs(deliveries: list[Delivery]) -> list[Pair]:
    """Group the deliveries of one route by window, model and thinking level.

    Returns:
        The pairs, with the ones that have an accepted outcome first in each window.
    """
    groups: dict[tuple[str, str, str], Pair] = {}
    for d in deliveries:
        if d.status == "mixed_route":
            continue
        key = (d.window, d.model, d.effort)
        pair = groups.setdefault(key, Pair(*key, [], []))
        (pair.counted if d.status == "counted" else pair.rest).append(d)
    windows = list(WINDOWS)
    return sorted(
        groups.values(),
        key=lambda p: (
            windows.index(p.window),
            not p.merged,
            p.high if p.merged else 0,
            p.model,
            p.effort,
        ),
    )


def dominates(a: Pair, b: Pair) -> bool:
    """Tell if a pair is no worse on both axes and better on one.

    The full price range must be on one side, so an uncertain price never decides.

    Returns:
        True when ``a`` dominates ``b``.
    """
    no_worse = a.rate >= b.rate and a.high <= b.low
    return no_worse and (a.rate > b.rate or a.low < b.high)


def dominators(pair: Pair, others: list[Pair]) -> list[Pair]:
    """List the pairs of the same window that dominate a pair.

    Returns:
        The pairs, or an empty list for a pair on the frontier.
    """
    return [o for o in others if o.window == pair.window and o.merged and dominates(o, pair)]


def firm(pair: Pair, others: list[Pair]) -> bool:
    """Tell if the samples are large enough to act on the position of a pair.

    A small sample cannot show that a large one is dominated.

    Returns:
        True when the pair, and one pair that dominates it if there is one, are large samples.
    """
    better = dominators(pair, others)
    return not pair.provisional and (not better or any(not o.provisional for o in better))


def wilson(good: int, total: int) -> tuple[float, float]:
    """Give the 95% interval of a rate, as if each PR were independent.

    Returns:
        The low and the high end.
    """
    rate, z2 = good / total, Z95**2
    middle = (rate + z2 / (2 * total)) / (1 + z2 / total)
    half = Z95 / (1 + z2 / total) * math.sqrt(rate * (1 - rate) / total + z2 / (4 * total**2))
    return max(0.0, middle - half), min(1.0, middle + half)


def cost_interval(pair: Pair) -> tuple[float, float] | None:
    """Resample whole deliveries, because the PRs of one delivery are not independent.

    Returns:
        The 95% interval of the high price per merged PR, or None for a small sample.
    """
    if len(pair.counted) < MIN_RESAMPLED:
        return None
    # A fixed seed keeps the committed output stable.
    source = random.Random(0)
    costs = []
    for _ in range(RESAMPLES):
        sample = source.choices(pair.counted, k=len(pair.counted))
        if merged := sum(d.merged for d in sample):
            costs.append(spend(sample, "high") / merged)
    costs.sort()
    return costs[int(0.025 * len(costs))], costs[int(0.975 * len(costs)) - 1]


def money(value: float) -> str:
    """Format a price.

    Returns:
        The price with cents.
    """
    return f"{value:,.2f}"


def span(low: float, high: float) -> str:
    """Format a price range.

    Returns:
        One price when both ends are the same.
    """
    return money(high) if money(low) == money(high) else f"{money(low)} to {money(high)}"


def position(pair: Pair, others: list[Pair]) -> str:
    """Name the place of a pair in its window.

    Returns:
        ``frontier``, ``dominated``, or ``no outcome`` for a pair without a merged PR.
    """
    if not pair.merged:
        return "no outcome"
    return "dominated" if dominators(pair, others) else "frontier"


def pairs_csv(found: list[Pair]) -> str:
    """Print the dataset with one row per window, model and thinking level.

    Returns:
        The CSV text.
    """
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        "window,model,thinking_level,runs,deliveries,accepted_outcomes,closed_unmerged,"
        "success_rate,success_low,success_high,spend_low_usd,spend_high_usd,"
        "cost_per_accepted_low_usd,cost_per_accepted_high_usd,cost_ci95_low_usd,"
        "cost_ci95_high_usd,other_runs,other_spend_high_usd,other_deliveries_unknown_spend,"
        "small_sample,position,position_is_provisional,dominated_by".split(",")
    )
    for p in found:
        rates = [f"{v:.4f}" for v in (p.rate, *wilson(p.merged, p.decided))] if p.decided else []
        costs = [f"{v:.4f}" for v in (p.low, p.high)] if p.merged else []
        ci = [f"{v:.2f}" for v in cost_interval(p) or ()] if p.merged else []
        known = p.counted or any(d.high is not None for d in p.rest)
        writer.writerow(
            [
                *(p.window, p.model, p.effort, sum(d.runs for d in p.counted), len(p.counted)),
                *(p.merged, p.closed),
                *(rates or [""] * 3),
                *(
                    [f"{spend(p.counted, s):.4f}" for s in ("low", "high")]
                    if p.counted
                    else [""] * 2
                ),
                *(costs or [""] * 2),
                *(ci or [""] * 2),
                sum(d.runs for d in p.rest),
                f"{spend(p.rest, 'high'):.4f}" if known else "",
                sum(d.high is None for d in p.rest),
                "yes" if p.provisional else "no",
                position(p, found),
                ("no" if firm(p, found) else "yes") if p.merged else "",
                "; ".join(o.name for o in dominators(p, found)) if p.merged else "",
            ]
        )
    return out.getvalue()


def table(head: str, rows: Sequence[Sequence[object]]) -> str:
    """Print a Markdown table.

    Returns:
        The table text.
    """
    names = head.split(" | ")
    lines = [names, ["---"] * len(names), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def result_table(found: list[Pair]) -> str:
    """Print the raw numbers behind each point.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if p.merged):
        low, high = wilson(p.merged, p.decided)
        ci = cost_interval(p)
        no_pr = [d for d in p.rest if d.status == "no_pr"]
        rows.append(
            (
                p.window.title(),
                p.name,
                sum(d.runs for d in p.counted),
                len(p.counted),
                f"{p.merged} of {p.decided}",
                f"{p.rate:.0%} ({low:.0%} to {high:.0%})",
                span(spend(p.counted, "low"), spend(p.counted, "high")),
                f"**{span(p.low, p.high)}**",
                f"{ci[0]:.0f} to {ci[1]:.0f}" if ci else "sample too small",
                money((spend(p.counted, "high") + spend(no_pr, "high")) / p.merged),
                position(p, found).title() + ("" if firm(p, found) else ", provisional"),
            )
        )
    head = (
        "Window | Model / thinking level | Runs | Deliveries | Merged of decided PRs | "
        "Success rate (95% interval) | Total spend, USD | USD per merged PR | "
        "95% interval, USD | USD per merged PR with no-PR threads | Position"
    )
    return table(head, rows)


def scope_table(found: list[Pair]) -> str:
    """Split the current pairs by repository, the largest known difference between them.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if p.merged and p.window == "current"):
        for scope in ("public", "private", "mixed"):
            some = [d for d in p.counted if d.scope == scope]
            if merged := sum(d.merged for d in some):
                name = {"public": "this repository", "mixed": "both"}.get(scope, "private")
                rows.append((p.name, name, len(some), merged, money(spend(some, "high") / merged)))
    head = "Model / thinking level | Repository | Deliveries | Merged PRs | USD per merged PR"
    return table(head, rows)


def coverage_table(deliveries: list[Delivery]) -> str:
    """Show what the comparison leaves out, and why.

    Returns:
        The Markdown table.
    """
    rows = []
    for window in WINDOWS:
        for status, reason in STATUSES.items():
            some = [d for d in deliveries if (d.window, d.status) == (window, status)]
            if not some:
                continue
            unknown = sum(d.high is None for d in some)
            cost = money(spend(some, "high")) if unknown < len(some) else "unknown"
            if 0 < unknown < len(some):
                cost += f" and {unknown} unknown"
            counts = (len(some), sum(d.merged for d in some), sum(d.closed for d in some))
            rows.append((window.title(), reason, *counts, cost))
    return table("Window | Group | Deliveries | Merged | Closed | Spend, USD, high price", rows)


def no_outcome_table(found: list[Pair]) -> str:
    """List the pairs that cannot have a point on the chart.

    Returns:
        The Markdown table.
    """
    rows = []
    for p in (p for p in found if not p.merged):
        unknown = sum(d.high is None for d in p.rest)
        cost = money(spend(p.rest, "high")) if unknown < len(p.rest) else "unknown"
        reasons = sorted({STATUSES[d.status] for d in p.rest})
        rows.append(
            (p.window.title(), p.name, sum(d.runs for d in p.rest), cost, "; ".join(reasons))
        )
    return table("Window | Model / thinking level | Runs | Known spend, USD | Why no point", rows)


def route_verdict(route: JsonObject, found: list[Pair]) -> str:
    """Say what the data shows about one route of ``router.yaml``.

    Returns:
        One sentence.
    """
    if route["acceptable_outcome"] != MERGE_OUTCOME:
        return f"Not measured. Its outcome is `{route['acceptable_outcome']}`, not a merged PR."
    key = (route["model"], route["effort"])
    match = [p for p in found if (p.model, p.effort) == key and p.merged]
    if not match:
        return "Not measured. No counted delivery used it."
    pair = match[0]
    better = dominators(pair, found)
    size = f"{pair.merged} merged PRs in the {pair.window} window"
    if not better:
        return f"On the frontier, {size}" + (", provisional." if pair.provisional else ".")
    names = ", ".join(f"{o.name} ({o.merged} merged)" for o in better)
    doubt = "" if firm(pair, found) else ", provisional"
    return f"Dominated{doubt}, {size}. Cheaper: {names}."


def route_table(config: JsonObject, found: list[Pair]) -> str:
    """Give one verdict per current factory route.

    Returns:
        The Markdown table.
    """
    routes = cast("dict[str, JsonObject]", config["routes"])
    rows = [
        (f"`{name}`", label(str(r["model"]), str(r["effort"])), route_verdict(r, found))
        for name, r in routes.items()
    ]
    return table("Route | Model / thinking level | Verdict", rows)


def points(found: list[Pair]) -> list[Point]:
    """Turn the pairs with an accepted outcome into chart points.

    Returns:
        The points.
    """
    return [
        Point(
            panel=p.window,
            name=p.name,
            detail=f"{p.merged} of {p.decided} PRs, ${p.high:,.2f}",
            firm=firm(p, found),
            low=p.low,
            high=p.high,
            rate=p.rate,
            frontier=position(p, found) == "frontier",
            provisional=p.provisional,
        )
        for p in found
        if p.merged
    ]


def fill(document: str, block: str) -> str:
    """Put the generated block between the markers of the document.

    Returns:
        The new document.

    Raises:
        ValueError: When the document does not have each marker once, in order.
    """
    if document.count(START) != 1 or document.count(END) != 1:
        raise ValueError(f"the document needs one {START} and one {END}")
    before, rest = document.split(START)
    if END not in rest:
        raise ValueError(f"{END} is before {START}")
    return f"{before}{START}\n\n{block}\n\n{END}{rest.split(END)[1]}"


def build(root: Path) -> dict[Path, str]:
    """Make every output from the committed input.

    Returns:
        The text for each output path.

    Raises:
        ValueError: When an input does not fit. The message starts with the file name.
    """
    source = root / "frontier/deliveries.jsonl"
    try:
        deliveries = load(source.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{source.name}: {exc}") from exc
    found = pairs(deliveries)
    config = cast("JsonObject", yaml.safe_load((root / "router.yaml").read_text(encoding="utf-8")))
    document = root / "FRONTIER.md"
    sections = (
        ("### Numbers behind each point", result_table(found)),
        ("### Current factory routes", route_table(config, found)),
        ("### Current window by repository", scope_table(found)),
        ("### Pairs with spend but no point", no_outcome_table(found)),
        ("### Coverage", coverage_table(deliveries)),
    )
    block = "\n\n".join(f"{title}\n\n{text}" for title, text in sections)
    return {
        root / "frontier/pairs.csv": pairs_csv(found),
        root / "frontier/frontier.svg": draw(points(found), WINDOWS),
        document: fill(document.read_text(encoding="utf-8"), block),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Write the outputs, or check that they are current.

    Returns:
        0 on success, 1 when ``--check`` finds a stale output, 2 when an input does not fit.
    """
    parser = argparse.ArgumentParser(description="Build the model cost and quality frontier.")
    parser.add_argument("--check", action="store_true", help="write nothing, report stale files")
    parser.add_argument("--root", type=Path, default=ROUTER, help="the router directory")
    args = parser.parse_args(argv)
    try:
        outputs = build(args.root)
        stale = [
            path
            for path, text in outputs.items()
            if not path.is_file() or path.read_text(encoding="utf-8") != text
        ]
        if not args.check:
            for path in stale:
                path.write_text(outputs[path], encoding="utf-8", newline="\n")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        print(f"error: cannot build the frontier: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    for path in stale:
        print(f"{'stale' if args.check else 'wrote'}: {path}")
    if args.check and stale:
        print(f"error: run `{REGENERATE}` and commit the result", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
