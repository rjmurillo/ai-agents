#!/usr/bin/env python3
"""
check_docs_safety.py - Guard against wrong hook command examples in docs.

Flags markdown lines where a command string reads $TOOL_INPUT or $TOOL_OUTPUT,
quoted or not. Claude Code sets neither one: a hook reads one JSON object from
stdin (https://code.claude.com/docs/en/hooks). Quotes do not repair the example.

Usage:
    python scripts/check_docs_safety.py
    python scripts/check_docs_safety.py skills/my-skill/
    python scripts/check_docs_safety.py SKILL.md references/script-integration-framework.md

With no argument it scans this skill's SKILL.md and two reference files. A
directory argument scans that skill's SKILL.md plus every
references/**/*.md (recursive). A file argument scans that file.

Exit codes:
    0 - no unsafe patterns found (the scanned file count is printed)
    1 - unsafe patterns found
    2 - bad input: unreadable path, or a directory with no SKILL.md
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_TOOL_VARIABLE = re.compile(r"\$\{?TOOL_(?:IN|OUT)PUT\b")


def default_targets(repo_root: Path) -> list[Path]:
    return [
        repo_root / "SKILL.md",
        repo_root / "references" / "script-integration-framework.md",
        repo_root / "references" / "synthesis-protocol.md",
    ]


def scan_file(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception as exc:
        raise RuntimeError(f"Cannot read {path}: {exc}") from exc

    return [
        f"{path}:{idx}: {line.strip()}"
        for idx, line in enumerate(lines, start=1)
        if "command:" in line and _TOOL_VARIABLE.search(line)
    ]


def expand_target(target: Path) -> list[Path]:
    """Return the files to scan for one CLI argument.

    A directory expands to its SKILL.md plus references/**/*.md. A directory
    with no SKILL.md is not a skill and expands to nothing, so the caller exits
    2 as skill_modularity_audit.py does. Any other path is returned as-is so
    scan_file reports an unreadable file.
    """
    if not target.is_dir():
        return [target]
    skill_file = target / "SKILL.md"
    if not skill_file.is_file():
        return []
    files: list[Path] = [skill_file]
    references = target / "references"
    if references.is_dir():
        files.extend(sorted(references.rglob("*.md")))
    return files


_HELP_EPILOG = """\
examples:
  %(prog)s my-skill
  %(prog)s skills/review skills/build

exit codes:
  0  no unsafe patterns found
  1  unsafe patterns found
  2  unreadable path, or a directory with no SKILL.md
"""


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser."""
    parser = argparse.ArgumentParser(
        prog="check_docs_safety.py",
        description=(
            "Flag $TOOL_INPUT or $TOOL_OUTPUT in markdown command examples. A hook "
            "reads its input from stdin. With no argument, scans this skill's default docs."
        ),
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help=(
            "Skill directory (scans SKILL.md and references/**/*.md, recursive) "
            "or markdown file. Repeatable."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_root = Path(__file__).resolve().parents[1]

    if args.paths:
        targets: list[Path] = []
        for raw in args.paths:
            expanded = expand_target(Path(raw).resolve())
            if not expanded:
                print(
                    f"Not a skill directory: {raw} (no SKILL.md found).",
                    file=sys.stderr,
                )
                return 2
            targets.extend(expanded)
    else:
        targets = default_targets(repo_root)

    all_issues: list[str] = []
    try:
        for target in targets:
            all_issues.extend(scan_file(target))
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if all_issues:
        print("Unsafe command interpolation found. A hook reads its input from stdin:")
        for issue in all_issues:
            print(f"  - {issue}")
        return 1

    print(f"No unsafe command interpolation patterns found ({len(targets)} files scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
