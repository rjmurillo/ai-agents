#!/usr/bin/env python3
"""Score the vernacular gate on labeled excerpts from merged changes (issue #8342).

Each case is an excerpt of one Markdown file at one merged commit, the lines that
commit changed, and labels: ``expect`` lists the tells an author should fix, and
``literal`` lists matches a gate should stay quiet on, each with the reason.

The runner calls ``find_tells`` of ``vernacular_rules.py`` and compares ``(line, kind)``
pairs. A tree with no gate module reports nothing, so it scores every tell as a
miss. That is the before number. No model and no network call is used.

Exit codes: 0 scored, 2 usage, corpus, or gate-load error.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict

if TYPE_CHECKING:
    from collections.abc import Callable

    Finder = Callable[[str, set[int]], list[tuple[int, str]]]

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "evals" / "vernacular-gate" / "fixtures" / "corpus.jsonl"
GATE = Path("scripts") / "ci" / "vernacular_rules.py"
SPLITS = ("dev", "heldout")
EXIT_CONFIG = 2


class Case(TypedDict):
    """One labeled excerpt. ``expect`` holds the line and kind of each tell."""

    id: str
    split: str
    text: str
    changed: list[int]
    expect: list[tuple[int, str]]
    literal: list[tuple[int, str, str]]


class Score(NamedTuple):
    """The counts and F1 of one split."""

    cases: int
    hits: int
    misses: int
    false_alarms: int
    f1: float
    wrong: list[str]


def _problem(cases: list[Case]) -> str | None:
    if not cases:
        return "the corpus holds no cases"
    for case in cases:
        missing = sorted(Case.__required_keys__ - case.keys())
        if missing or case["split"] not in SPLITS:
            return f"case {case.get('id')}: bad split or missing {missing}"
    repeated = [name for name, seen in Counter(case["id"] for case in cases).items() if seen > 1]
    return f"repeated case ids: {repeated}" if repeated else None


def load_corpus(path: Path) -> list[Case]:
    """Read the labeled cases.

    Args:
        path: A JSON Lines file with one case per line.

    Returns:
        The cases.

    Raises:
        ValueError: When a line is not JSON, or a case is malformed or repeated.
    """
    lines = path.read_text(encoding="utf-8").split("\n")
    cases: list[Case] = [json.loads(line) for line in lines if line]
    problem = _problem(cases)
    if problem:
        raise ValueError(problem)
    return cases


def load_finder(root: Path) -> Finder | None:
    """Load the gate's rules from a checkout.

    Args:
        root: The checkout to score. One process can load one checkout only.

    Returns:
        A function from a text and its changed lines to tells, or None with no gate.

    Raises:
        ValueError: When the checkout has a gate but no usable word list.
    """
    if not (root / GATE).is_file():
        return None
    sys.path.insert(0, str(root))
    rules = importlib.import_module("scripts.ci.vernacular_rules")
    try:
        banned = rules.load_banned_words(root)
    except rules.VernacularError as exc:
        raise ValueError(str(exc)) from exc
    return lambda text, changed: [
        (tell.line, tell.kind) for tell in rules.find_tells(text, changed, banned)
    ]


def score(cases: list[Case], finder: Finder | None) -> Score:
    """Compare what *finder* reports with the labels.

    Args:
        cases: The labeled cases.
        finder: The gate, or None to score a checkout without one.

    Returns:
        The score.
    """
    hits = misses = false_alarms = 0
    wrong: list[str] = []
    for case in cases:
        want = Counter((line, kind) for line, kind in case["expect"])
        got = Counter(finder(case["text"], set(case["changed"])) if finder else [])
        hits += (want & got).total()
        misses += (want - got).total()
        false_alarms += (got - want).total()
        wrong += [f"{case['id']}: missed {kind} at line {line}" for line, kind in want - got]
        wrong += [f"{case['id']}: false alarm {kind} at line {line}" for line, kind in got - want]
    total = 2 * hits + misses + false_alarms
    f1 = round(2 * hits / total, 3) if total else 0.0
    return Score(len(cases), hits, misses, false_alarms, f1, wrong)


def main(argv: list[str] | None = None) -> int:
    """Print the score of each split.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(description="Score the vernacular gate on labeled excerpts")
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    parser.add_argument("--root", type=Path, default=ROOT, help="Checkout whose gate is scored")
    parser.add_argument("--show", choices=SPLITS, help="List each wrong answer in one split")
    args = parser.parse_args(argv)
    try:
        cases = load_corpus(args.corpus)
        finder = load_finder(args.root)
    except (OSError, ValueError, TypeError, AttributeError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    results = {
        split: score([case for case in cases if case["split"] == split], finder) for split in SPLITS
    }
    results["all"] = score(cases, finder)
    print(f"gate: {args.root / GATE if finder else 'none'}")
    for name, row in results.items():
        print(
            f"{name}: cases={row.cases} tells={row.hits + row.misses} hits={row.hits} "
            f"misses={row.misses} false_alarms={row.false_alarms} f1={row.f1:.3f}"
        )
    if args.show:
        print("\n".join(results[args.show].wrong))
    return 0


if __name__ == "__main__":
    sys.exit(main())
