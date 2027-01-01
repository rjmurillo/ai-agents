"""Compare the cost and the merge rate of each model and thinking level in the factory.

The input holds one row per delivery: the threads that share pull requests, with their spend.
The outputs are one row per model and thinking level, a Pareto chart, and the generated parts
of ``FRONTIER.md``, which owns the method.

Usage:
    uv run --frozen python -m scripts.factory.model_frontier          # write the outputs
    uv run --frozen python -m scripts.factory.model_frontier --check  # exit 1 when one is stale
"""

from __future__ import annotations

import argparse
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.factory.dispatch_rules import InputError
from scripts.factory.model_frontier_chart import Point, draw
from scripts.factory.model_frontier_pairs import Pair, doubt, pairs, position
from scripts.factory.model_frontier_report import (
    coverage_table,
    no_outcome_table,
    pairs_csv,
    result_table,
    scope_table,
)
from scripts.factory.model_frontier_routes import read_routes, route_table, verdict
from scripts.factory.model_frontier_rows import WINDOWS, load
from scripts.factory.model_frontier_switch import switch_table, switch_verdict

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

ROUTER = Path(__file__).resolve().parents[2] / ".project-toolkit/factory/router"
REGENERATE = "uv run --frozen python -m scripts.factory.model_frontier"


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
            low=p.low,
            high=p.high,
            rate=p.rate,
            frontier=position(p, found) == "frontier",
            small_sample=p.small_sample,
            doubt=doubt(p, found),
        )
        for p in found
        if p.merged
    ]


def fill(document: str, name: str, block: str) -> str:
    """Put a generated block between its markers, or raise ``InputError`` when they do not fit.

    Returns:
        The new document.
    """
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    once = document.count(start) == document.count(end) == 1
    InputError.unless(once, f"the document needs one {start} and one {end}")
    before, rest = document.split(start)
    InputError.unless(end in rest, f"{end} is before {start}")
    return f"{before}{start}\n\n{block}\n\n{end}{rest.split(end)[1]}"


@contextmanager
def naming(path: Path) -> Generator[str]:
    """Read a file, and put its name in front of every error that its content causes.

    Yields:
        The text of the file.

    Raises:
        InputError: When the content does not fit.
    """
    try:
        yield path.read_text(encoding="utf-8")
    except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        plain = isinstance(exc, (ValueError, yaml.YAMLError))
        message = f"{path.name}: {exc if plain else repr(exc)}"
        raise InputError(message) from exc


def build(root: Path) -> dict[Path, str]:
    """Make every output from the committed input, or raise ``InputError`` with the file name.

    Returns:
        The text for each output path.
    """
    with naming(root / "frontier/deliveries.jsonl") as text:
        deliveries = load(text)
    found = pairs(deliveries)
    with naming(root / "router.yaml") as text:
        config = yaml.safe_load(text)
        InputError.unless(isinstance(config, dict), "the file is not a mapping")
        routes = read_routes(config)
    sections = (
        ("### Numbers behind each point", result_table(found)),
        ("### Current factory routes", route_table(routes, found)),
        ("### Switch from high to medium", switch_table(routes, found)),
        ("### Current window by repository", scope_table(found)),
        ("### Pairs without a point", no_outcome_table(found)),
        ("### Coverage", coverage_table(deliveries)),
    )
    block = "\n\n".join(f"{title}\n\n{text}" for title, text in sections)
    summary = f"{verdict(routes, found)}\n{switch_verdict(routes, found)}"
    document = root / "FRONTIER.md"
    with naming(document) as text:
        page = fill(fill(text, "verdict", summary), "frontier", block)
    return {
        root / "frontier/pairs.csv": pairs_csv(found),
        root / "frontier/frontier.svg": draw(points(found), WINDOWS),
        document: page,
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
            if not path.is_file() or path.read_bytes() != text.encode()
        ]
        for path in stale:
            if not args.check:
                path.write_text(outputs[path], encoding="utf-8", newline="\n")
            print(f"{'stale' if args.check else 'wrote'}: {path}")
    except (OSError, InputError) as exc:
        print(f"error: cannot build the frontier: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.check and stale:
        print(f"error: run `{REGENERATE}` and commit the result", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
