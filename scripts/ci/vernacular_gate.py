#!/usr/bin/env python3
"""Fail a pull request whose changed prose carries AI vernacular or banned words.

Issue #8342. The gate reads the Markdown lines a pull request adds or edits, and
the pull request body in CI. ``vernacular_rules.py`` picks the findings. With
``--output-dir`` it writes ``findings.json``, which the ``Vernacular Suggestions``
workflow posts as review suggestions.

Generated copies are out of scope: the fix belongs in the source, which is scanned.
``evals/`` and ``tests/`` hold sample text. The scanner reads no code comments.

A human maintainer can apply the ``ci:skip-vernacular`` label when a finding is a
literal use. The scan still runs and prints its findings, but it exits 0.

Exit codes: 0 clean or bypassed, 1 findings, 2 usage, git, or rule-file error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.ci.diff_line_scope import parse_changed_lines  # noqa: E402
from scripts.ci.vernacular_rules import (  # noqa: E402
    find_tells,
    load_banned_words,
    source_lines,
    unscanned_lines,
)
from scripts.ci.vernacular_suggest import suggest_line  # noqa: E402

BYPASS_LABEL = "ci:skip-vernacular"
FINDINGS_FILE = "findings.json"
BODY = "pull request body"
SUFFIXES = (".md", ".tmpl", ".mustache")

_SKIPPED_PREFIXES = (
    # Rendered or mirrored from templates/ and src/claude/ by build_all.py.
    ".claude/rules/",
    ".github/agents/",
    ".github/instructions/",
    "docs/agent-catalog.md",
    "src/claude/agents/",
    "src/claude/rules/",
    "src/codex/",
    "src/copilot-cli/agents/",
    "src/copilot-cli/instructions/",
    "src/copilot-cli/skills/",
    "src/cursor/",
    "src/hermes/",
    "src/muse/",
    "src/vs-code-agents/",
    # Sample text, archives, and vendored files.
    ".agents/archive/",
    "evals/",
    "node_modules/",
    "tests/",
)


class GateError(Exception):
    """The gate could not run, so it has no verdict."""


@dataclass(frozen=True)
class Finding:
    """One finding, with the changed line a review comment goes on."""

    path: str
    line: int
    column: int
    kind: str
    match: str
    note: str
    anchor: int
    text: str
    suggestion: str | None


@dataclass
class Report:
    """What the run read and what it found."""

    findings: list[Finding] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    files: int = 0
    lines: int = 0
    skipped: int = 0


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotePath=false", *args],
        capture_output=True,
        check=False,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if result.returncode != 0:
        raise GateError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def in_scope(path: str, root: Path) -> bool:
    """Return whether *path* is authored prose rather than a copy or sample text."""
    if not path.endswith(SUFFIXES) or path.startswith(_SKIPPED_PREFIXES):
        return False
    parts = path.split("/")
    rendered = len(parts) == 5 and parts[:3] == ["src", "claude", "skills"]
    if rendered and parts[4] == "SKILL.md":
        return not (root / "templates" / "skills" / f"{parts[3]}.SKILL.md.tmpl").is_file()
    return True


def scan_text(path: str, text: str, changed: set[int], banned: set[str], report: Report) -> None:
    """Add the findings on the *changed* lines of one text to *report*."""
    report.files += 1
    report.lines += len(changed)
    lines = source_lines(text)
    tells = find_tells(text, changed, banned)
    marks: dict[int, list[tuple[int, str]]] = {}
    for tell in tells:
        marks.setdefault(tell.line, []).append((tell.column, tell.match))
    for tell in tells:
        source = lines[tell.anchor - 1]
        fixed = suggest_line(source, marks[tell.line]) if tell.anchor == tell.line else None
        report.findings.append(Finding(path=path, text=source, suggestion=fixed, **asdict(tell)))
    opened, hidden = unscanned_lines(text, changed)
    if opened is not None and hidden:
        report.notices.append(
            f"{path}: the code fence at line {opened} never closes, "
            f"so {hidden} changed line(s) after it went unscanned"
        )


def scan_diff(root: Path, base: str, head: str, banned: set[str], report: Report) -> None:
    """Scan each authored prose file that *head* changed since it left *base*."""
    diff = _git(root, "diff", "--unified=0", "--no-color", "--find-renames", f"{base}...{head}")
    for path, changed in sorted(parse_changed_lines(diff).items()):
        if not changed or not path.endswith(SUFFIXES):
            continue
        if not in_scope(path, root):
            report.skipped += 1
            continue
        scan_text(path, _git(root, "show", f"{head}:{path}"), changed, banned, report)


def load_pull_request(event: Path) -> dict[str, Any]:
    """Return the ``pull_request`` object of a GitHub event file."""
    try:
        pull = json.loads(event.read_text(encoding="utf-8"))["pull_request"]
        pull["base"]["ref"], pull["head"]["sha"], pull["user"]["type"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GateError(f"{event} is not a pull_request event: {exc!r}") from exc
    return dict(pull)


def is_bypassed(pull: dict[str, Any]) -> bool:
    """Return whether the bypass label is on the pull request. Case does not matter."""
    return any(label["name"].lower() == BYPASS_LABEL for label in pull.get("labels") or [])


def _escape(text: str) -> str:
    """Escape text for a workflow command, so scanned prose cannot start one."""
    for char, code in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        text = text.replace(char, code)
    return text


def print_report(report: Report, *, bypassed: bool, annotate: bool) -> None:
    """Print each finding, each notice, and what the run read."""
    level = "notice" if bypassed else "error"
    for item in report.findings:
        place = f"{item.path}:{item.line}:{item.column}"
        print(f"{place}: {item.kind}: {item.match!r} ({item.note})")
        if item.suggestion is not None:
            print(f"  suggestion: {item.suggestion.strip()}")
        if annotate:
            where = "" if item.path == BODY else f" file={_escape(item.path)},line={item.anchor}"
            detail = _escape(f"{item.path} line {item.line}: {item.match!r}: {item.note}")
            print(f"::{level}{where}::{detail}")
    for notice in report.notices:
        print(f"NOTICE: {notice}")
        if annotate:
            print(f"::warning::{_escape(notice)}")
    print(
        f"{len(report.findings)} finding(s) in {report.lines} changed line(s) of "
        f"{report.files} text(s); {report.skipped} generated or sample file(s) skipped"
    )
    if bypassed:
        print(
            f"BYPASSED: the {BYPASS_LABEL} label is on this pull request, so findings do not fail."
        )
    elif report.findings:
        print(
            "Rewrite each line, or put a literal use in backticks. When a finding is a false "
            f"positive, a human maintainer can lift it with the {BYPASS_LABEL} label; "
            "do not apply it yourself (CONTRIBUTING.md, Bypassing the Vernacular Gate)."
        )


def write_findings(report: Report, output_dir: Path, *, bypassed: bool) -> None:
    """Write the findings a review comment can carry. A bypassed run posts none."""
    posted = [] if bypassed else [asdict(f) for f in report.findings if f.path != BODY]
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"findings": posted}, indent=2)
    (output_dir / FINDINGS_FILE).write_text(payload + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Scan changed prose for AI vernacular")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base-ref", help="Scan HEAD against this ref")
    source.add_argument("--event", type=Path, help="GitHub pull_request event file")
    parser.add_argument("--head-ref", default="HEAD", help="Ref to scan with --base-ref")
    parser.add_argument("--output-dir", type=Path, help=f"Directory for {FINDINGS_FILE}")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    args = parser.parse_args(argv)

    report = Report()
    bypassed = False
    try:
        banned = load_banned_words()
        base, head = args.base_ref, args.head_ref
        if args.event:
            pull = load_pull_request(args.event)
            base, head = f"origin/{pull['base']['ref']}", pull["head"]["sha"]
            bypassed = is_bypassed(pull)
            body = pull.get("body") or ""
            if body and pull["user"]["type"] != "Bot":
                every_line = set(range(1, len(source_lines(body)) + 1))
                scan_text(BODY, body, every_line, banned, report)
        scan_diff(args.repo_root, base, head, banned, report)
        if args.output_dir:
            write_findings(report, args.output_dir, bypassed=bypassed)
    except (GateError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print_report(report, bypassed=bypassed, annotate=args.event is not None)
    kinds = Counter(item.kind for item in report.findings)
    if kinds:
        print("By kind: " + ", ".join(f"{kind}={count}" for kind, count in sorted(kinds.items())))
    return 1 if report.findings and not bypassed else 0


if __name__ == "__main__":
    sys.exit(main())
