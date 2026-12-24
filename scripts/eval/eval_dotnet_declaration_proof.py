#!/usr/bin/env python3
"""Score .NET declaration proof against the shipped doc-accuracy scanner.

Trial for ADR-124 (issue #8244). It makes no model call and edits nothing: every
artifact goes to a temporary directory unless ``--output`` names a report. The
corpus is read from Git blobs, so later document edits do not change a score.

The protocol, targets, and decision rule are in evals/adr-124-dotnet-proof/README.md.

Exit codes: 0 every scored target met, 1 a target missed, 2 bad corpus or
arguments, or an unwritable report, 3 the .NET SDK, reference pack, or Git was
unavailable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
import traceback
from collections import Counter
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import TypeAlias

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.dotnet_proof import arms
from scripts.dotnet_proof.arms import (
    CorpusError,
    Findings,
    ProofArm,
    Record,
    ScannerArm,
    ToolError,
)

MIN_CAUGHT = 0.90
MIN_PRESERVED = 0.97
MAX_WALL_SECONDS = 10.0
MAX_RSS_KIB = 331_036
INVENTED = "invented-dotnet"
# The scanner runs Git in this process, so a hung Git call surfaces as its own error.
SCANNER_GIT_ERROR = arms.doc_accuracy.subprocess.SubprocessError
CAUSES = frozenset({"package", "example", INVENTED})
MEASURES = ("caught", "preserved", "reported")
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

Json: TypeAlias = "dict[str, Json] | list[Json] | str | float | bool | None"
Judge = Callable[[dict[str, str]], Findings]
# The cause of each leftover name, by fence key and then by name.
Labels = dict[str, dict[str, str]]


def dump_rows(value: Json, indent: str = "") -> str:
    """Render JSON with each innermost record on one line, so a diff shows one record.

    Returns:
        The JSON text.
    """
    inner = indent + "  "
    match value:
        case dict():
            children, (opening, closing) = list(value.values()), "{}"
            labels = [f"{json.dumps(key)}: " for key in value]
        case list():
            children, (opening, closing) = value, "[]"
            labels = [""] * len(value)
        case _:
            return json.dumps(value)
    if not any(isinstance(child, (dict, list)) for child in children):
        return json.dumps(value)
    rows = ",\n".join(
        f"{inner}{label}{dump_rows(child, inner)}"
        for label, child in zip(labels, children, strict=True)
    )
    return f"{opening}\n{rows}\n{indent}{closing}"


def score_cases(judge: Judge, corpus: dict[str, str], cases: Record) -> list[Record]:
    """Judge every case in one batch. Each edited case gets its own copy of the document.

    Returns:
        One row per case with its outcome.
    """
    edited = {
        f"{case['id']}/{case['doc']}": arms.edit_fence(corpus[case["doc"]], case)
        for case in [*cases["pairs"], *cases["drift"]]
    }
    found = judge({**corpus, **edited})

    def names(case: Record, *, changed: bool) -> set[str]:
        doc = f"{case['id']}/{case['doc']}" if changed else case["doc"]
        named: set[str] = found.get(arms.fence_key(doc, case["fence"]), set())
        return named

    rows = []
    for case in cases["pairs"]:
        caught = case["invented"] in names(case, changed=True)
        preserved = case["valid"] not in names(case, changed=False)
        rows.append({**_label(case, "pairs"), "caught": caught, "preserved": preserved})
    for group, changed in (("drift", True), ("packages", False)):
        for case in cases[group]:
            reported = case["name"] in names(case, changed=changed)
            rows.append({**_label(case, group), "reported": reported})
    return rows


def _label(case: Record, group: str) -> Record:
    return {"id": case["id"], "group": group, "split": case["split"]}


def tally(rows: list[Record], split: str) -> dict[str, list[int]]:
    """Add up one split.

    Returns:
        The correct and total counts for each measure.
    """
    counts: dict[str, list[int]] = {}
    for row in rows:
        if row["split"] != split:
            continue
        for measure in row.keys() & set(MEASURES):
            name = row["group"] if measure == "reported" else measure
            entry = counts.setdefault(name, [0, 0])
            entry[0] += row[measure]
            entry[1] += 1
    counts["correct"] = [sum(c[i] for c in counts.values()) for i in (0, 1)]
    return dict(sorted(counts.items()))


def count(found: Findings) -> int:
    """Count each name once per fence, the unit that T4 bounds.

    Returns:
        The number of findings.
    """
    return sum(len(names) for names in found.values())


def count_occurrences(found: Findings, docs: dict[str, str]) -> int:
    """Count every whole-word use of each finding in its own fence.

    Returns:
        The number of uses.
    """
    fences = arms.all_fences(docs)
    return sum(
        len(re.findall(rf"\b{re.escape(name)}\b", fences[key]))
        for key, names in found.items()
        for name in names
    )


def count_kinds(names: arms.BoundNames) -> dict[str, int]:
    """Group the adapter's records by kind.

    Returns:
        The number of names of each kind.
    """
    return dict(sorted(Counter(row["kind"] for rows in names.values() for row in rows).items()))


def count_dropped(names: arms.BoundNames, found: Findings) -> int:
    """Count the unknown bare names that both arms drop without a finding.

    Returns:
        The number of uses.
    """
    return sum(
        row["kind"] == "unresolved" and row["name"] not in found.get(key, set())
        for key, rows in names.items()
        for row in rows
    )


def cause_of(labels: Labels, key: str, name: str) -> str:
    """Look up why the proof left a name over.

    Returns:
        The recorded cause without its detail, or an empty string.
    """
    recorded = labels.get(key) or {}
    return recorded.get(name, "").split(":")[0]


def require_causes(found: dict[str, Findings], labels: dict[str, Labels]) -> None:
    """Refuse leftover names that nobody explained, and list all of them at once.

    Raises:
        CorpusError: A name in some document set has no recorded cause, or an unknown one.
    """
    unknown = [
        f"{group}: {key} {name}"
        for group, leftover in found.items()
        for key, names in sorted(leftover.items())
        for name in sorted(names)
        if cause_of(labels[group], key, name) not in CAUSES
    ]
    if unknown:
        message = f"no recorded cause for {unknown}"
        raise CorpusError(message)


def count_causes(found: Findings, labels: Labels) -> Counter[str]:
    """Group leftover names by the cause recorded for that name in that fence.

    Run ``require_causes`` first. A name without a cause counts under an empty one here.

    Returns:
        The number of names with each cause.
    """
    return Counter(cause_of(labels, key, name) for key, names in found.items() for name in names)


def count_payoff(docs: dict[str, str], names: arms.BoundNames, labels: Labels) -> Record:
    """Count what the proof found in documents nobody seeded.

    Returns:
        The leftover names of each fence, their causes, and what stayed unjudged.
    """
    found = ProofArm.judge(docs, names)
    causes = count_causes(found, labels)
    return {
        "causes": dict(sorted(causes.items())),
        "invented": causes[INVENTED],
        "kinds": count_kinds(names),
        "dropped": count_dropped(names, found),
        "findings": {key: sorted(left) for key, left in sorted(found.items())},
    }


def audit_markers(
    docs: dict[str, str], scanner: ScannerArm, names: arms.BoundNames, labels: Labels
) -> Record:
    """Show what each marked document would report if its marker went away.

    Returns:
        One row per marked document.
    """
    unresolved, markers = scanner.scan(docs)
    audit = {}
    for doc, sdk in markers.items():
        only = {doc: docs[doc]}
        left = ProofArm.judge(only, names)
        causes = count_causes(left, labels)
        languages = Counter(claim["language"] for claim, _ in unresolved if claim["file"] == doc)
        other = languages.total() - languages["csharp"]
        rows = [row for key in arms.all_fences(only) for row in names[key]]
        audit[doc] = {
            "sdk": sdk,
            "scanner_csharp": languages["csharp"],
            "proof_csharp": count(left),
            "package": causes["package"],
            "example": causes["example"],
            "other_languages": other,
            "framework_names": sum(row["kind"] == "proven" for row in rows),
            "retirable": count(left) + other == 0,
        }
    return audit


def summarize_markers(audit: Record) -> dict[str, int]:
    """Count the marked documents by what would keep the marker in place.

    Returns:
        The number of documents in each group.
    """
    rows = list(audit.values())
    return {
        "marked": len(rows),
        "retirable": sum(row["retirable"] for row in rows),
        "package_names_left": sum(row["package"] > 0 for row in rows),
        "mix_framework_and_package": sum(
            row["package"] > 0 and row["framework_names"] > 0 for row in rows
        ),
        "only_example_names_left": sum(
            row["example"] > 0 and not row["package"] and not row["other_languages"] for row in rows
        ),
        "only_other_languages_left": sum(
            row["other_languages"] > 0 and not row["proof_csharp"] for row in rows
        ),
    }


def check_targets(report: Record) -> dict[str, bool]:
    """Compare a report with the targets declared before the first proof run.

    Returns:
        Whether each target was met.
    """
    held = report["arms"]["proof"]["heldout"]
    rates = {name: correct / total for name, (correct, total) in held.items() if total}
    missed = [name for name in ("drift", "packages") if held[name][0] != held[name][1]]
    left = {arm: report["arms"][arm]["canonical_findings"] for arm in ("proof", "unmarked")}
    return {
        "T1_invented_caught": rates["caught"] >= MIN_CAUGHT,
        "T2_valid_preserved": rates["preserved"] >= MIN_PRESERVED,
        "T3_drift_and_packages": not missed,
        "T4_findings_left": left["proof"] * 2 <= left["unmarked"],
        "T5_wall_seconds": report["proof_cost"]["wall_seconds"] <= MAX_WALL_SECONDS,
        "T6_peak_rss": report["proof_cost"]["peak_rss_kib"] <= MAX_RSS_KIB,
        "T7_invented_in_the_wild": any(p["invented"] for p in report["payoff"].values()),
    }


def measure_scanner(docs: dict[str, str]) -> tuple[dict[str, float], list[Record]]:
    """Time one scan by the incumbent.

    Call this before anything else in the process: the peak is the process high-water mark.
    ``resource`` exists on POSIX only, so the module loads here and not at import time.

    Returns:
        The cost of the scan, and the symbol index it built.
    """
    started = time.monotonic()
    symbols = arms.doc_accuracy.run_assessment(arms.REPO_ROOT, [])["source_symbols"]
    indexed = time.monotonic()
    ScannerArm(symbols, honor_markers=False).scan(docs)
    ended = time.monotonic()
    usage = import_module("resource")
    cost = {
        "wall_seconds": round(ended - started, 2),
        "index_seconds": round(indexed - started, 2),
        "peak_rss_kib": usage.getrusage(usage.RUSAGE_SELF).ru_maxrss,
    }
    return cost, symbols


def load_json(path: Path) -> Record:
    """Read one frozen file.

    Returns:
        The parsed object.

    Raises:
        CorpusError: The file is not JSON.
    """
    try:
        value: Record = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        message = f"{path.name} is not JSON: {exc}"
        raise CorpusError(message) from exc
    return value


def load_trial(trial: Path) -> tuple[Record, Record]:
    """Read the frozen files and the documents they name.

    Returns:
        The parsed JSON files, and the text of each document set.
    """
    names = ("corpus", "history", "cases", "labels")
    data = {n: load_json(trial / f"{n}.json") for n in names}
    sets = {
        "canonical": data["corpus"]["canonical"],
        "generated": data["corpus"]["generated"],
        "before_repairs": data["history"]["canonical"],
    }
    docs = {
        name: {row["path"]: arms.read_blob(row["blob"]) for row in rows}
        for name, rows in sets.items()
    }
    return data, docs


def score_arm(judge: Judge, docs: Record, cases: Record) -> Record:
    """Run one arm over the cases and both document sets.

    Returns:
        The arm's scores and findings.
    """
    rows = score_cases(judge, docs["canonical"], cases)
    copies = judge(docs["generated"])
    left = judge(docs["canonical"])
    return {
        "dev": tally(rows, "dev"),
        "heldout": tally(rows, "heldout"),
        "canonical_findings": count(left),
        "generated_findings": count(copies),
        "canonical_occurrences": count_occurrences(left, docs["canonical"]),
        "generated_occurrences": count_occurrences(copies, docs["generated"]),
        "wrong": [row for row in rows if not all(row.get(m, True) for m in MEASURES)],
        "findings": {key: sorted(names) for key, names in sorted(left.items())},
    }


def evaluate(dotnet_root: Path, trial: Path) -> Record:
    """Run the whole trial.

    Returns:
        The report.
    """
    data, docs = load_trial(trial)
    scanner_cost, symbols = measure_scanner(docs["canonical"])
    labels = data["labels"]
    unmarked = ScannerArm(symbols, honor_markers=False)
    with tempfile.TemporaryDirectory() as folder:
        proof = ProofArm(dotnet_root, Path(folder))
        judges: dict[str, Judge] = {
            "shipped": ScannerArm(symbols, honor_markers=True),
            "unmarked": unmarked,
            "proof": proof,
        }
        scores = {name: score_arm(judge, docs, data["cases"]) for name, judge in judges.items()}
        bound = {"canonical": proof.bind(arms.all_fences(docs["canonical"]))}
        # T5 and T6 bound this run, one pass over the canonical corpus.
        proof_cost = proof.cost
        older = arms.all_fences(docs["before_repairs"])
        bound["before_repairs"] = proof.bind(older, PAYOFF_IMPORTS)
    require_causes({name: ProofArm.judge(docs[name], bound[name]) for name in bound}, labels)
    payoff = {name: count_payoff(docs[name], bound[name], labels[name]) for name in bound}
    markers = audit_markers(docs["canonical"], unmarked, bound["canonical"], labels["canonical"])
    report = {
        "corpus_commit": data["corpus"]["corpus_commit"],
        "arms": scores,
        "scanner_cost": scanner_cost,
        "proof_cost": proof_cost,
        "tool_sha256": {
            **proof.tool_digests,
            "BindFences.cs": arms.file_digest(arms.TRIAL / "adapter" / "BindFences.cs"),
            "doc_accuracy.py": arms.file_digest(arms.SCANNER),
        },
        "markers": markers,
        "marker_summary": summarize_markers(markers),
        "payoff": payoff,
    }
    return {**report, "targets": check_targets(report)}


def print_summary(report: Record) -> None:
    """Print the scores, costs, and targets. The JSON report holds the rest."""
    for name, arm in report["arms"].items():
        print(name, {key: value for key, value in arm.items() if key not in {"wrong", "findings"}})
    for key in ("scanner_cost", "proof_cost", "marker_summary"):
        print(key, report[key])
    for name, payoff in report["payoff"].items():
        print("payoff", name, {key: value for key, value in payoff.items() if key != "findings"})
    print("targets", report["targets"])


def main(argv: list[str] | None = None) -> int:
    """Run the trial from the command line.

    Returns:
        The exit code described in the module docstring.
    """
    parser = argparse.ArgumentParser(description="Score .NET declaration proof for ADR-124.")
    parser.add_argument("--dotnet-root", type=Path, default=Path.home() / ".dotnet")
    parser.add_argument("--trial", type=Path, default=arms.TRIAL)
    parser.add_argument("--output", type=Path, help="Write the full JSON report here")
    args = parser.parse_args(argv)
    try:
        report = evaluate(args.dotnet_root, args.trial)
        print_summary(report)
        if args.output:
            args.output.write_text(dump_rows(report) + "\n", encoding="utf-8")
    except (LookupError, TypeError, AttributeError):
        # A frozen file with the wrong shape. The traceback tells it from a harness bug.
        traceback.print_exc()
        return 2
    except (CorpusError, ValueError, OSError) as exc:
        print(f"error: {exc!r}", file=sys.stderr)
        return 2
    except (ToolError, ImportError, SCANNER_GIT_ERROR) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return 0 if all(report["targets"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
