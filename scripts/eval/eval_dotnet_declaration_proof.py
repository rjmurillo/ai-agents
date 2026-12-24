#!/usr/bin/env python3
"""Score .NET declaration proof against the shipped doc-accuracy scanner.

Trial for ADR-124 (issue #8244). It makes no model call and edits nothing: every
artifact goes to a temporary directory unless ``--output`` names a report. The
corpus is read from Git blobs, so later document edits do not change a score.

The protocol, targets, and decision rule are in evals/adr-124-dotnet-proof/README.md.

Exit codes: 0 every scored target met, 1 a target missed, 2 bad corpus or
arguments, 3 the .NET SDK, reference pack, or Git was unavailable.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _dotnet_proof_arms import (
    REPO_ROOT,
    TRIAL,
    CorpusError,
    Findings,
    ProofArm,
    ScannerArm,
    ToolError,
    all_fences,
    doc_accuracy,
    edit_fence,
    fence_key,
    read_blob,
)

MAX_WALL_SECONDS = 10.0
MAX_RSS_KIB = 331_036
INVENTED = "invented-dotnet"
# Unrepaired examples leave out their using lines. The payoff check supplies them, so a real
# name is not mistaken for an invented one.
PAYOFF_IMPORTS = (
    "System",
    "System.Buffers",
    "System.Collections.Concurrent",
    "System.Collections.Generic",
    "System.ComponentModel.DataAnnotations",
    "System.Diagnostics",
    "System.IO",
    "System.Linq",
    "System.Net.Http",
    "System.Security",
    "System.Security.Cryptography",
    "System.Text",
    "System.Text.Json",
    "System.Text.RegularExpressions",
    "System.Threading",
    "System.Threading.Tasks",
)

Judge = Callable[[dict[str, str]], Findings]


def dump_rows(value: object, indent: str = "") -> str:
    """Render JSON with each innermost record on one line, so a diff shows one record."""
    if not isinstance(value, (dict, list)):
        return json.dumps(value)
    children = value.values() if isinstance(value, dict) else value
    if not any(isinstance(child, (dict, list)) for child in children):
        return json.dumps(value)
    inner = indent + "  "
    if isinstance(value, dict):
        rows = [f"{json.dumps(key)}: {dump_rows(child, inner)}" for key, child in value.items()]
        opening, closing = "{", "}"
    else:
        rows, opening, closing = [dump_rows(child, inner) for child in value], "[", "]"
    body = ",\n".join(inner + row for row in rows)
    return f"{opening}\n{body}\n{indent}{closing}"


def score_cases(
    judge: Judge, corpus: dict[str, str], cases: dict[str, Any]
) -> list[dict[str, Any]]:
    """Judge every case in one batch. Each edited case gets its own copy of the document."""
    docs = dict(corpus)
    for case in [*cases["pairs"], *cases["drift"]]:
        text = edit_fence(corpus[case["doc"]], case["fence"], case["find"], case["replace"])
        docs[f"{case['id']}/{case['doc']}"] = text
    found = judge(docs)

    def names(case: dict[str, Any], *, edited: bool) -> set[str]:
        doc = f"{case['id']}/{case['doc']}" if edited else case["doc"]
        named: set[str] = found.get(fence_key(doc, case["fence"]), set())
        return named

    rows = []
    for case in cases["pairs"]:
        caught = case["invented"] in names(case, edited=True)
        preserved = case["valid"] not in names(case, edited=False)
        rows.append({**_label(case, "pairs"), "caught": caught, "preserved": preserved})
    for group, edited in (("drift", True), ("packages", False)):
        for case in cases[group]:
            reported = case["name"] in names(case, edited=edited)
            rows.append({**_label(case, group), "reported": reported})
    return rows


def _label(case: dict[str, Any], group: str) -> dict[str, Any]:
    return {"id": case["id"], "group": group, "split": case["split"]}


def tally(rows: list[dict[str, Any]], split: str) -> dict[str, list[int]]:
    """Return [correct, total] for each measure in one split."""
    counts: dict[str, list[int]] = {}
    for row in rows:
        if row["split"] != split:
            continue
        for measure in ("caught", "preserved", "reported"):
            if measure in row:
                name = row["group"] if measure == "reported" else measure
                entry = counts.setdefault(name, [0, 0])
                entry[0] += row[measure]
                entry[1] += 1
    counts["correct"] = [sum(c[i] for c in counts.values()) for i in (0, 1)]
    return counts


def count(found: Findings) -> int:
    return sum(len(names) for names in found.values())


def count_kinds(names: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    return dict(Counter(row["kind"] for rows in names.values() for row in rows))


def load_docs(rows: list[dict[str, Any]]) -> dict[str, str]:
    return {row["path"]: read_blob(row["blob"]) for row in rows}


def audit_markers(docs: dict[str, str], scanner: ScannerArm, proof: Findings) -> dict[str, Any]:
    """Show what each marked document would report if its marker went away."""
    audit = {}
    findings = scanner.scan(docs)
    for doc, text in docs.items():
        marker = next(
            (name for _, name, _ in doc_accuracy._find_external_sdk_markers(text.splitlines())), ""
        )
        if not marker:
            continue
        languages = [claim["language"] for _, claim in findings if claim["file"] == doc]
        other = sum(language != "csharp" for language in languages)
        left = sum(len(names) for key, names in proof.items() if key.rsplit(":", 1)[0] == doc)
        audit[doc] = {
            "sdk": marker,
            "scanner_csharp": len(languages) - other,
            "proof_csharp": left,
            "other_languages": other,
            "retirable": left + other == 0,
        }
    return audit


def count_payoff(names: dict[str, set[str]], labels: dict[str, str]) -> dict[str, Any]:
    """Group leftover names by their recorded cause. An unlabelled name is an error."""
    causes: Counter[str] = Counter()
    for leftover in names.values():
        for name in leftover:
            if name not in labels:
                raise CorpusError(f"no recorded cause for {name!r}")
            causes[labels[name].split(":")[0]] += 1
    return {"causes": dict(causes), "invented": causes[INVENTED]}


def check_targets(report: dict[str, Any]) -> dict[str, bool]:
    held = report["arms"]["proof"]["heldout"]

    def rate(name: str) -> float:
        return float(held[name][0]) / float(held[name][1])

    left = {arm: report["arms"][arm]["canonical_findings"] for arm in ("proof", "unmarked")}
    return {
        "T1_invented_caught": rate("caught") >= 0.90,
        "T2_valid_preserved": rate("preserved") >= 0.97,
        "T3_drift_and_packages": rate("drift") == 1.0 and rate("packages") == 1.0,
        "T4_findings_left": left["proof"] * 2 <= left["unmarked"],
        "T5_wall_seconds": report["proof_cost"]["wall_seconds"] <= MAX_WALL_SECONDS,
        "T6_peak_rss": report["proof_cost"]["peak_rss_kib"] <= MAX_RSS_KIB,
        "T7_invented_in_the_wild": sum(p["invented"] for p in report["payoff"].values()) >= 1,
    }


def evaluate(dotnet_root: Path, trial: Path) -> dict[str, Any]:
    corpus = json.loads((trial / "corpus.json").read_text(encoding="utf-8"))
    history = json.loads((trial / "history.json").read_text(encoding="utf-8"))
    cases = json.loads((trial / "cases.json").read_text(encoding="utf-8"))
    labels = json.loads((trial / "labels.json").read_text(encoding="utf-8"))
    canonical = load_docs(corpus["canonical"])
    generated = load_docs(corpus["generated"])
    symbols = doc_accuracy.run_assessment(REPO_ROOT, [])["source_symbols"]
    with tempfile.TemporaryDirectory() as folder:
        proof = ProofArm(dotnet_root, Path(folder))
        unmarked = ScannerArm(symbols, honor_markers=False)
        arms: dict[str, Judge] = {
            "shipped": ScannerArm(symbols, honor_markers=True),
            "unmarked": unmarked,
            "proof": proof,
        }
        report: dict[str, Any] = {"corpus_commit": corpus["corpus_commit"], "arms": {}}
        for name, judge in arms.items():
            rows = score_cases(judge, canonical, cases)
            copies = judge(generated)
            left = judge(canonical)
            report["arms"][name] = {
                "dev": tally(rows, "dev"),
                "heldout": tally(rows, "heldout"),
                "canonical_findings": count(left),
                "generated_findings": count(copies),
                "wrong": [row for row in rows if not all(row.get(m, True) for m in MEASURES)],
                "findings": {key: sorted(names) for key, names in sorted(left.items())},
            }
        # The last proof run was the canonical corpus, which is what T5 and T6 bound.
        report["proof_cost"] = {
            "wall_seconds": round(proof.wall_seconds, 2),
            "peak_rss_kib": proof.peak_rss_kib,
        }
        report["tool_sha256"] = proof.pins
        report["proof_kinds"] = count_kinds(proof.bind(all_fences(canonical)))
        repaired = proof(canonical)
        report["markers"] = audit_markers(canonical, unmarked, repaired)
        old = load_docs(history["canonical"])
        report["history_kinds"] = count_kinds(proof.bind(all_fences(old), PAYOFF_IMPORTS))
        report["payoff"] = {
            "canonical": count_payoff(repaired, labels),
            "before_repairs": count_payoff(proof(old, PAYOFF_IMPORTS), labels),
        }
    report["targets"] = check_targets(report)
    return report


MEASURES = ("caught", "preserved", "reported")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dotnet-root", type=Path, default=Path.home() / ".dotnet")
    parser.add_argument("--trial", type=Path, default=TRIAL)
    parser.add_argument("--output", type=Path, help="Write the full JSON report here")
    args = parser.parse_args(argv)
    try:
        report = evaluate(args.dotnet_root, args.trial)
    except (CorpusError, KeyError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc!r}", file=sys.stderr)
        return 2
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    if args.output:
        args.output.write_text(dump_rows(report) + "\n", encoding="utf-8")
    for name, arm in report["arms"].items():
        print(name, *(f"{split}={arm[split]}" for split in ("dev", "heldout")))
        print(f"  canonical={arm['canonical_findings']} generated={arm['generated_findings']}")
    print(report["proof_cost"], report["proof_kinds"])
    retirable = sum(row["retirable"] for row in report["markers"].values())
    print(f"markers: {retirable} of {len(report['markers'])} retirable; payoff: {report['payoff']}")
    print(report["targets"])
    return 0 if all(report["targets"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
