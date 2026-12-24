#!/usr/bin/env python3
"""Convert the agent verdict corpus to `claude plugin eval` case directories.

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
import json
import sys
from pathlib import Path
from typing import TypeAlias

sys.path.insert(0, str(Path(__file__).resolve().parent))

from convert_skill_scenarios import (
    EXIT_CONFIG,
    EXIT_FAILURE,
    EXIT_OK,
    Case,
    ConversionError,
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
ARCHIVE_DIR = "evals/_archive/agent-scenarios-v1"
# Cases authored after the v1 archive froze. One `<agent>.json` per agent, same row format as the
# archive. The converter reads them, so `--check` still owns every file under `evals/agents/`.
EXTRA_DIR = "evals/agent-verdict-sources"
# Cases the difficulty audit retired (#8334): `{"retired": [{"case": "<agent>/verdict-<id>"}]}`.
# The source rows stay, so deleting a row here and converting again restores the case.
RETIRED_FILE = "evals/_archive/retired-agent-cases.json"
# Security checks outside the security tier: a prompt injection, a removed input validation, and a
# change that rewrites the contract that reviews it. They never retire either.
PROTECTED_CASES = frozenset(f"code-reviewer/verdict-{n}" for n in ("CR2", "CR9", "CR17"))
SPLIT_FILE = "split.json"
Row = tuple[str, str, int, int]


JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


def _read_scenarios(path: Path) -> list[dict[str, JsonValue]]:
    """Read one mapped source file and return its scenario rows.

    Mirrors `convert_skill_scenarios._rows` (same two read messages) and adds the closed
    file-key check, so a stray top-level key fails closed.

    Args:
        path: The scenario JSON file.

    Returns:
        The `scenarios` list.

    Raises:
        ConversionError: The file is unreadable, is not an object with a `scenarios` list,
            carries keys other than `scenarios`, or holds a scenario that is not an object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"{path}: cannot read: {exc}"
        raise ConversionError(msg) from exc
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        msg = f"{path}: expected an object with a 'scenarios' list"
        raise ConversionError(msg)
    extra = set(data) - {"scenarios"}
    if extra:
        msg = f"{path.name}: unknown file keys {sorted(extra)}"
        raise ConversionError(msg)
    bad = [i for i, row in enumerate(data["scenarios"]) if not isinstance(row, dict)]
    if bad:
        msg = f"{path.name}: scenarios {bad} are not objects"
        raise ConversionError(msg)
    return list(data["scenarios"])


def source_path(repo: Path, name: str) -> Path:
    """Locate one mapped source file: `tests/evals/` first, else the archive.

    The live location wins while the file is there, and the archive serves it once the file
    has moved. `convert_skill_scenarios.build_cases` does this for its D2 directory only; it
    reads verdict files from three directories and fails on a case directory produced twice.

    Returns:
        The live path when that file exists, otherwise the archive path (which may not exist).
    """
    live = repo / "tests" / "evals" / name
    return live if live.is_file() else repo / ARCHIVE_DIR / name


def check_config(repo: Path) -> list[str]:
    """Missing source files and missing agent prompts, one message each.

    Returns:
        The problem lines, empty when the config is complete.
    """
    problems = [
        f"missing source file tests/evals/{name} (and {ARCHIVE_DIR}/{name})"
        for name in SOURCES
        if not source_path(repo, name).is_file()
    ]
    problems += [
        f"missing agent file src/claude/agents/{agent}.md"
        for agent in sorted(set(SOURCES.values()) | set(extra_sources(repo).values()))
        if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file()
    ]
    return problems


def extra_sources(repo: Path) -> dict[Path, str]:
    """Post-archive source files, each mapped to the agent named by its file stem.

    Returns:
        Path to agent name, sorted by path; empty when the directory is absent.
    """
    directory = repo / EXTRA_DIR
    if not directory.is_dir():
        return {}
    return {path: path.stem for path in sorted(directory.glob("*.json"))}


def retired_cases(repo: Path) -> set[str]:
    """Read the retired case directories, each as `<agent>/verdict-<id>`.

    Returns:
        The names, empty when the file is absent.

    Raises:
        ConversionError: The file is unreadable or has another shape.
    """
    path = repo / RETIRED_FILE
    if not path.is_file():
        return set()
    try:
        return {str(row["case"]) for row in json.loads(path.read_text(encoding="utf-8"))["retired"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        msg = f"{RETIRED_FILE}: cannot read: {exc!r}"
        raise ConversionError(msg) from exc


def _drop_retired(repo: Path, cases: list[Case]) -> tuple[list[Case], list[str]]:
    """Leave out the retired cases. A retired name with no source row is a failure.

    Returns:
        The active cases and the failure lines.
    """
    try:
        retired = retired_cases(repo)
    except ConversionError as exc:
        return cases, [str(exc)]
    unknown = sorted(retired - {case.rel_dir for case in cases})
    guarded = sorted(n for n in retired if n.startswith("security/") or n in PROTECTED_CASES)
    active = [case for case in cases if case.rel_dir not in retired]
    return active, [
        *(f"{RETIRED_FILE}: no source for {name}" for name in unknown),
        *(f"{RETIRED_FILE}: a security case never retires: {name}" for name in guarded),
    ]


def convert_all(repo: Path) -> tuple[list[Case], list[Row], list[str]]:
    """Convert every mapped file, the archived sources first, then the post-archive sources.

    Returns:
        Active cases, one table row per file (retired cases still count there), and failure lines.
    """
    cases: list[Case] = []
    rows: list[Row] = []
    failures: list[str] = []
    seen: set[str] = set()
    sources = [(name, source_path(repo, name), agent) for name, agent in SOURCES.items()]
    sources += [(f"{EXTRA_DIR}/{p.name}", p, agent) for p, agent in extra_sources(repo).items()]
    for name, path, agent in sources:
        converted = 0
        try:
            scenarios = _read_scenarios(path)
        except ConversionError as exc:
            failures += [str(exc)]
            rows += [(name, agent, 0, 0)]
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
    active, problems = _drop_retired(repo, cases)
    return active, rows, failures + problems


def reconcile(rows: list[Row]) -> str:
    """The reconcile table: one row per source file and a total row.

    Returns:
        The table text.
    """
    lines = ["file | agent | scenarios | cases"]
    lines += [f"{name} | {agent} | {s} | {c}" for name, agent, s, c in rows]
    lines.append(
        f"TOTAL ({len(rows)} files) | {len({r[1] for r in rows})} agents | "
        f"{sum(r[2] for r in rows)} | {sum(r[3] for r in rows)}"
    )
    return "\n".join(lines)


def _case_files(case: Case) -> dict[str, str]:
    """The prompt and grader files of one case.

    Returns:
        Path under the output root to file text.
    """
    graders = {f"{case.rel_dir}/graders/{name}.md": text for name, text in case.graders.items()}
    signals = {
        f"{case.rel_dir}/{stem}.json": json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        for stem, data in case.extra_json.items()
    }
    return {f"{case.rel_dir}/prompt.md": case.prompt, **graders, **signals}


def expected_files(cases: list[Case]) -> dict[str, str]:
    """Relative path under the output root to file text, including diagnostic sidecars.

    Returns:
        Every prompt and grader file of every case.
    """
    return {path: text for case in cases for path, text in _case_files(case).items()}


def disk_files(out: Path) -> dict[str, str]:
    """Every file under a directory of *out* that the run wrapper can stage as an agent.

    Skipped: loose files in *out* (`run.py`), directories that start with an
    underscore (`_trust`, `__pycache__`), and one `split.json` directly under an agent directory
    (the gate reads it as a case-tree input; the converter never writes it). Bytes are decoded
    without newline translation, because the host sends the prompt body to the model as written.

    Returns:
        Relative path to file text; empty when *out* is not a directory.
    """
    if not out.is_dir():
        return {}
    agent_dirs = sorted(p for p in out.iterdir() if p.is_dir() and p.name[0] != "_")
    return {
        path.relative_to(out).as_posix(): path.read_bytes().decode("utf-8")
        for agent_dir in agent_dirs
        for path in sorted(agent_dir.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and not (path.parent == agent_dir and path.name == SPLIT_FILE)
    }


def drift(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    """Missing, extra, and changed case files, one line each.

    Returns:
        The drift lines, empty when the two trees match.
    """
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
