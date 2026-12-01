#!/usr/bin/env python3
"""Convert the agent verdict corpus under `tests/evals/` to `claude plugin eval` case directories.

Thin layer over `convert_skill_scenarios`: the verdict mapping, grader files, and writer are
reused unchanged. This file adds the explicit source-to-agent map, the fail-closed collection,
and the `--check` drift comparison. Output goes to `evals/agents/<agent>/verdict-<id>/`.

    python3 scripts/eval/convert_agent_scenarios.py            # write the tree
    python3 scripts/eval/convert_agent_scenarios.py --check    # compare with the tree on disk
    python3 scripts/eval/convert_agent_scenarios.py --dry-run  # print the table only

Exit codes: 0 ok, 1 conversion failure or drift, 2 config (missing source or agent file).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from convert_skill_scenarios import (
    EXIT_CONFIG,
    EXIT_FAILURE,
    EXIT_OK,
    Case,
    ConversionError,
    _rows,
    convert_verdict,
    write_cases,
)

SOURCES: dict[str, str] = {
    "analyst-scenarios.json": "analyst",
    "architect-scenarios.json": "architect",
    "code-reviewer-scenarios.json": "code-reviewer",
    "code-simplifier-scenarios.json": "code-simplifier",
    "critic-scenarios.json": "critic",
    "implementer-scenarios.json": "implementer",
    "orchestrator-scenarios.json": "orchestrator",
    "pr-test-analyzer-scenarios.json": "pr-test-analyzer",
    "qa-scenarios.json": "qa",
    "security-scenarios.json": "security",
    "silent-failure-hunter-scenarios.json": "silent-failure-hunter",
    "qa-approval-parity-scenarios.json": "qa",
    "qa-target-repo-verification-scenarios.json": "qa",
    "security-target-repo-verification-scenarios.json": "security",
}
Row = tuple[str, str, int, int]


def check_config(repo: Path) -> list[str]:
    """Missing source files and missing agent prompts, one message each."""
    problems = [
        f"missing source file tests/evals/{name}"
        for name in SOURCES
        if not (repo / "tests" / "evals" / name).is_file()
    ]
    for agent in sorted(set(SOURCES.values())):
        if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file():
            problems.append(f"missing agent file src/claude/agents/{agent}.md")
    return problems


def convert_all(repo: Path) -> tuple[list[Case], list[Row], list[str]]:
    """Convert every mapped file. Returns cases, one table row per file, and failure lines."""
    cases: list[Case] = []
    rows: list[Row] = []
    failures: list[str] = []
    seen: set[str] = set()
    for name, agent in SOURCES.items():
        converted = 0
        try:
            data, scenarios = _rows(repo / "tests" / "evals" / name)
            if set(data) - {"scenarios"}:
                raise ConversionError(
                    f"{name}: unknown file keys {sorted(set(data) - {'scenarios'})}"
                )
        except ConversionError as exc:
            failures.append(str(exc))
            rows.append((name, agent, 0, 0))
            continue
        for scenario in scenarios:
            try:
                case = convert_verdict(agent, scenario)
            except ConversionError as exc:
                failures.append(f"{name}: {exc}")
                continue
            if case.rel_dir in seen:
                failures.append(f"{name}: duplicate case {case.rel_dir}")
                continue
            seen.add(case.rel_dir)
            cases.append(case)
            converted += 1
        rows.append((name, agent, len(scenarios), converted))
    return cases, rows, failures


def reconcile(rows: list[Row]) -> str:
    """The reconcile table: one row per source file and a total row."""
    lines = ["file | agent | scenarios | cases"]
    lines += [f"{name} | {agent} | {s} | {c}" for name, agent, s, c in rows]
    lines.append(
        f"TOTAL ({len(rows)} files) | {len(set(SOURCES.values()))} agents | "
        f"{sum(r[2] for r in rows)} | {sum(r[3] for r in rows)}"
    )
    return "\n".join(lines)


def expected_files(cases: list[Case]) -> dict[str, str]:
    """Relative path under the output root to file text, for the files the host reads."""
    files: dict[str, str] = {}
    for case in cases:
        files[f"{case.rel_dir}/prompt.md"] = case.prompt
        for name, text in case.graders.items():
            files[f"{case.rel_dir}/graders/{name}.md"] = text
    return files


def disk_files(out: Path) -> dict[str, str]:
    """Every file under a directory of *out* that the run wrapper can stage as an agent.

    Skipped: loose files in *out* (`run.py`, `ledger.jsonl`) and directories that start with an
    underscore (`_trust`, `__pycache__`). Bytes are decoded without newline translation, because
    the host sends the prompt body to the model as written.
    """
    files: dict[str, str] = {}
    if not out.is_dir():
        return files
    for agent_dir in sorted(p for p in out.iterdir() if p.is_dir() and p.name[0] != "_"):
        for path in sorted(agent_dir.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(out).as_posix()] = path.read_bytes().decode("utf-8")
    return files


def drift(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    """Missing, extra, and changed case files, one line each."""
    lines = [f"missing: {p}" for p in sorted(expected.keys() - actual.keys())]
    lines += [f"extra: {p}" for p in sorted(actual.keys() - expected.keys())]
    lines += [
        f"changed: {p}" for p in sorted(expected.keys() & actual.keys()) if expected[p] != actual[p]
    ]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    default_root = Path(__file__).resolve().parents[2]
    parser.add_argument("--repo-root", type=Path, default=default_root)
    parser.add_argument("--out", type=Path, default=None, help="default: <repo-root>/evals/agents")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the table, write nothing")
    mode.add_argument("--check", action="store_true", help="compare conversion with the tree")
    args = parser.parse_args(argv)
    repo = args.repo_root.resolve()
    out = (args.out or repo / "evals" / "agents").resolve()
    problems = check_config(repo)
    if problems:
        print("\n".join(f"config error: {p}" for p in problems), file=sys.stderr)
        return int(EXIT_CONFIG)
    cases, rows, failures = convert_all(repo)
    print(reconcile(rows))
    if failures:
        print("\n".join(f"FAILED: {f}" for f in failures), file=sys.stderr)
        return int(EXIT_FAILURE)
    if args.check:
        lines = drift(expected_files(cases), disk_files(out))
        print("\n".join(lines) if lines else f"check: {len(cases)} cases match {out}")
        return int(EXIT_FAILURE if lines else EXIT_OK)
    if not args.dry_run:
        print(f"wrote {write_cases(cases, out)} files under {out}")
    return int(EXIT_OK)


if __name__ == "__main__":
    sys.exit(main())
