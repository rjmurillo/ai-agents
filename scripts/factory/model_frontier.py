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
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.dispatch_rules import InputError
from scripts.factory.model_frontier_chart import Point, draw
from scripts.factory.model_frontier_pairs import Pair, firm, pairs, position
from scripts.factory.model_frontier_report import (
    coverage_table,
    no_outcome_table,
    pairs_csv,
    result_table,
    route_table,
    scope_table,
)
from scripts.factory.model_frontier_rows import WINDOWS, load

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import JsonObject

ROUTER = Path(__file__).resolve().parents[2] / ".project-toolkit/factory/router"
START, END = "<!-- frontier:start -->", "<!-- frontier:end -->"
REGENERATE = "python -m scripts.factory.model_frontier"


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
    """Put the generated block between the markers, or raise ``InputError`` when they do not fit.

    Returns:
        The new document.
    """
    once = document.count(START) == document.count(END) == 1
    InputError.unless(once, f"the document needs one {START} and one {END}")
    before, rest = document.split(START)
    InputError.unless(END in rest, f"{END} is before {START}")
    return f"{before}{START}\n\n{block}\n\n{END}{rest.split(END)[1]}"


def build(root: Path) -> dict[Path, str]:
    """Make every output from the committed input.

    Returns:
        The text for each output path.

    Raises:
        InputError: When an input does not fit. The message starts with the file name.
    """
    source = root / "frontier/deliveries.jsonl"
    try:
        deliveries = load(source.read_text(encoding="utf-8"))
    except ValueError as exc:
        message = f"{source.name}: {exc}"
        raise InputError(message) from exc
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
