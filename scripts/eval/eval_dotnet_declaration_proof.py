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
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
TRIAL = REPO_ROOT / "evals" / "adr-124-dotnet-proof"
sys.path.insert(0, str(REPO_ROOT / "src" / "claude" / "skills" / "test" / "scripts"))

import doc_accuracy  # noqa: E402

SDK_VERSION = "10.0.404"
PACK_VERSION = "10.0.15"
MAX_WALL_SECONDS = 10.0
MAX_RSS_KIB = 331_036
TIMEOUT_SECONDS = 120
CSHARP = frozenset({"csharp", "cs", "c#"})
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
OBJECT_ID = re.compile(r"[0-9a-f]{40}")

Findings = dict[str, set[str]]
Judge = Callable[[dict[str, str]], Findings]


class CorpusError(Exception):
    """The frozen corpus or a case does not match the repository."""


class ToolError(Exception):
    """A pinned external tool is missing or failed."""


def read_blob(object_id: str) -> str:
    """Return one Git blob as text."""
    if not OBJECT_ID.fullmatch(object_id):
        raise CorpusError(f"not a Git object ID: {object_id!r}")
    try:
        done = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "cat-file", "blob", object_id],
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ToolError(f"cannot read blob {object_id}: {exc}") from exc
    return done.stdout.decode("utf-8")


def csharp_fences(text: str) -> dict[int, str]:
    """Map the line of each opening C# fence to its code, as the scanner splits fences."""
    fences: dict[int, str] = {}
    body: list[str] = []
    opened, language = 0, ""
    for number, line in enumerate(text.splitlines(), 1):
        if not opened:
            match = re.match(r"^```(\S*)", line)
            if match:
                opened, language, body = number, match[1].lower(), []
        elif line.startswith("```"):
            if language in CSHARP:
                fences[opened] = "\n".join(body)
            opened = 0
        else:
            body.append(line)
    return fences


def edit_fence(text: str, fence: int, find: str, replace: str) -> str:
    """Replace the first ``find`` inside one fence, keeping every line number."""
    code = csharp_fences(text).get(fence)
    if code is None or find not in code:
        raise CorpusError(f"fence {fence} does not contain {find!r}")
    lines = text.splitlines()
    end = fence + code.count("\n") + 1
    lines[fence:end] = code.replace(find, replace, 1).split("\n")
    return "\n".join(lines) + "\n"


def fence_key(doc: str, fence: int) -> str:
    return f"{doc}:{fence}"


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(folder: Path) -> str:
    """Hash the assembly names and contents of a folder in name order."""
    whole = hashlib.sha256()
    for path in sorted(folder.glob("*.dll")):
        whole.update(f"{path.name}:{file_digest(path)}\n".encode())
    return whole.hexdigest()


class ScannerArm:
    """The shipped scanner, run on document text against this repository's symbol index."""

    def __init__(self, symbols: list[dict[str, Any]], *, honor_markers: bool) -> None:
        self._honor_markers = honor_markers
        self._symbols = symbols

    def __call__(self, docs: dict[str, str]) -> Findings:
        found: Findings = {}
        for finding, claim in self.scan(docs):
            if claim["language"] == "csharp":
                key = fence_key(claim["file"], claim["line"])
                found.setdefault(key, set()).add(finding["evidence"]["symbol"])
        return found

    def scan(self, docs: dict[str, str]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Return each unresolved-symbol finding with its claim, in every language."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for path, text in docs.items():
                target = (root / path).resolve()
                if not target.is_relative_to(root):
                    raise CorpusError(f"document path leaves the scan folder: {path!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            assessment = {
                "source_symbols": self._symbols,
                "documentation_files": [{"path": path} for path in docs],
            }
            claims = doc_accuracy.run_claim_extraction(root, assessment)
        if not self._honor_markers:
            claims["external_sdk_files"] = {}
        result = doc_accuracy.run_compilability_check(assessment, claims)
        by_id = {claim["id"]: claim for claim in claims["claims"]}
        return [
            (finding, by_id[finding["claim_id"]])
            for finding in result["findings"]
            if "symbol" in finding["evidence"]
        ]


class ProofArm:
    """Roslyn binding against one pinned reference pack."""

    def __init__(self, dotnet_root: Path, build_dir: Path) -> None:
        self._dotnet = dotnet_root / "dotnet"
        roslyn = dotnet_root / "sdk" / SDK_VERSION / "Roslyn" / "bincore"
        packs = dotnet_root / "packs" / "Microsoft.NETCore.App.Ref"
        self._references = packs / PACK_VERSION / "ref" / "net10.0"
        for needed in (self._dotnet, roslyn / "csc.dll", self._references):
            if not needed.exists():
                raise ToolError(f"missing pinned input: {needed}")
        self.pins = {
            "csc.dll": file_digest(roslyn / "csc.dll"),
            "Microsoft.CodeAnalysis.CSharp.dll": file_digest(
                roslyn / "Microsoft.CodeAnalysis.CSharp.dll"
            ),
            "reference_pack": tree_digest(self._references),
        }
        self._adapter = build_dir / "BindFences.dll"
        self._build(roslyn, build_dir)
        self.wall_seconds = 0.0
        self.peak_rss_kib = 0

    def _build(self, roslyn: Path, build_dir: Path) -> None:
        libraries = [
            roslyn / "Microsoft.CodeAnalysis.dll",
            roslyn / "Microsoft.CodeAnalysis.CSharp.dll",
        ]
        references = [*sorted(self._references.glob("*.dll")), *libraries]
        source = TRIAL / "adapter" / "BindFences.cs"
        self._run(
            [str(self._dotnet), "exec", str(roslyn / "csc.dll"), "-nologo", "-nullable:enable"]
            + ["-langversion:latest", "-optimize+", f"-out:{self._adapter}", str(source)]
            + [f"-r:{path}" for path in references]
        )
        for library in libraries:
            (build_dir / library.name).write_bytes(library.read_bytes())
        framework = {"name": "Microsoft.NETCore.App", "version": "10.0.0"}
        config = {"runtimeOptions": {"tfm": "net10.0", "framework": framework}}
        (build_dir / "BindFences.runtimeconfig.json").write_text(
            json.dumps(config), encoding="utf-8"
        )

    @staticmethod
    def _run(command: list[str], stdin: str | None = None) -> str:
        env = {**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"}
        try:
            done = subprocess.run(
                command,
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
                env=env,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ToolError(f"{command[0]} did not finish: {exc}") from exc
        if done.returncode:
            raise ToolError(f"exit {done.returncode}: {(done.stderr or done.stdout)[-2000:]}")
        return done.stdout

    def bind(
        self, fences: dict[str, str], imports: tuple[str, ...] = ()
    ) -> dict[str, list[dict[str, Any]]]:
        """Return the adapter's record for every name in every fence."""
        peak = self._adapter.with_name("peak.txt")
        command = [str(self._dotnet), "exec", str(self._adapter), str(self._references)]
        command += imports
        started = time.monotonic()
        output = self._run(
            ["/usr/bin/time", "-f", "%M", "-o", str(peak), *command], json.dumps(fences)
        )
        self.wall_seconds = time.monotonic() - started
        self.peak_rss_kib = int(peak.read_text(encoding="utf-8").split()[-1])
        names = json.loads(output)
        if set(names) != set(fences):
            raise ToolError("adapter output is incomplete")
        return dict(names)

    def __call__(self, docs: dict[str, str], imports: tuple[str, ...] = ()) -> Findings:
        names = self.bind(all_fences(docs), imports)
        found: Findings = {}
        for doc, text in docs.items():
            declared = doc_accuracy._doc_example_definitions(text.splitlines()).get("csharp", set())
            for line in csharp_fences(text):
                key = fence_key(doc, line)
                unproven = unproven_names(names[key], declared)
                if unproven:
                    found[key] = unproven
        return found


def all_fences(docs: dict[str, str]) -> dict[str, str]:
    return {
        fence_key(doc, line): code
        for doc, text in docs.items()
        for line, code in csharp_fences(text).items()
    }


def unproven_names(rows: list[dict[str, Any]], declared: set[str]) -> set[str]:
    """Return the names that need a finding, given the types the whole document declares.

    A bare name that another fence declares is local to the document. A bare lowercase name is
    a variable the fragment left out. The shipped scanner drops both. A member that a bound
    receiver lacks is always a finding.
    """
    return {
        row["name"]
        for row in rows
        if row["kind"] == "missing"
        or (
            row["kind"] == "unresolved"
            and row["name"][:1].isupper()
            and row["name"] not in declared
        )
    }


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
        return found.get(fence_key(doc, case["fence"]), set())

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
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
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
