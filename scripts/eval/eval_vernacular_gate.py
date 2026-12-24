#!/usr/bin/env python3
"""Score the vernacular gate on labeled excerpts from merged changes (issue #8342).

Each case is an excerpt of one Markdown file at one merged commit, the lines that
commit changed, and labels: ``expect`` lists the tells an author should fix, and
``literal`` lists matches a gate should stay quiet on, each with the reason.

The runner calls ``find_tells`` from the gate module and compares ``(line, kind)``
pairs. A tree with no gate module reports nothing, so it scores every tell as a
miss. That is the before number. No model and no network call is used.

Exit codes: 0 scored, 2 usage, corpus, or gate-load error.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "evals" / "vernacular-gate" / "corpus.jsonl"
GATE = Path("scripts") / "ci" / "vernacular_gate.py"
SPLITS = ("dev", "heldout")

Finder = Callable[[str, set[int]], list[tuple[int, str]]]


def load_corpus(path: Path) -> list[dict[str, Any]]:
    """Return the cases, or raise ``ValueError`` naming the first bad one."""
    lines = path.read_text(encoding="utf-8").split("\n")
    cases: list[dict[str, Any]] = [json.loads(line) for line in lines if line]
    if not cases:
        raise ValueError(f"{path} holds no cases")
    for case in cases:
        missing = {"id", "split", "text", "changed", "expect", "literal"} - set(case)
        if missing or case["split"] not in SPLITS:
            raise ValueError(f"case {case.get('id')}: bad split or missing {sorted(missing)}")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError(f"{path} repeats a case id")
    return cases


def load_finder(root: Path) -> Finder | None:
    """Return the gate's finder from the checkout at *root*, or None with no gate."""
    path = root / GATE
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("vernacular_gate_under_test", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    banned = module.load_banned_words(root)
    return lambda text, changed: [
        (tell.line, tell.kind) for tell in module.find_tells(text, changed, banned)
    ]


def score(cases: list[dict[str, Any]], finder: Finder | None) -> dict[str, Any]:
    """Return hits, misses, false alarms, and F1 for *cases*."""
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
    return {
        "cases": len(cases),
        "tells": hits + misses,
        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "f1": round(2 * hits / total, 3) if total else 0.0,
        "wrong": wrong,
    }


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Score the vernacular gate on labeled excerpts")
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    parser.add_argument("--root", type=Path, default=ROOT, help="Checkout whose gate is scored")
    parser.add_argument("--show", choices=SPLITS, help="List each wrong answer in one split")
    args = parser.parse_args(argv)
    try:
        cases = load_corpus(args.corpus)
        finder = load_finder(args.root)
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    results = {
        split: score([case for case in cases if case["split"] == split], finder) for split in SPLITS
    }
    results["all"] = score(cases, finder)
    print(f"gate: {args.root / GATE if finder else 'none'}")
    for name, row in results.items():
        print(
            f"{name}: cases={row['cases']} tells={row['tells']} hits={row['hits']} "
            f"misses={row['misses']} false_alarms={row['false_alarms']} f1={row['f1']:.3f}"
        )
    if args.show:
        print("\n".join(results[args.show]["wrong"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
