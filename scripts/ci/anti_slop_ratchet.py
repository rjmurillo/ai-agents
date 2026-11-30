#!/usr/bin/env python3
"""Block increases in each adopted anti-slop rule across tracked source files."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.base_derived_ratchet import (
    EXIT_EXTERNAL,
    EXIT_OK,
    RuleCounts,
    build_parser,
    run,
)

_SCRIPT = "scripts/ci/anti_slop_ratchet.py"


def current_count(repo_root: Path) -> RuleCounts | None:
    """Scan with the same ruleset for the branch, merge base, and merged tree."""
    try:
        from scripts.ci import anti_slop_python, anti_slop_typescript
    except ImportError as exc:
        print(f"anti-slop scanner import failed: {exc}", file=sys.stderr)
        return None

    counts: RuleCounts = {}
    for scanner in (anti_slop_python.scan, anti_slop_typescript.scan):
        try:
            result = scanner(repo_root)
            if not result or counts.keys() & result.keys():
                raise ValueError("scanner returned no rule IDs or duplicate rule IDs")
            if any(type(value) is not int or value < 0 for value in result.values()):
                raise ValueError("scanner returned an invalid count")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            print(f"{scanner.__module__}: {exc}", file=sys.stderr)
            return None
        counts.update(result)
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    """Run the blocking ratchet or print the complete current measurement."""
    parser = build_parser(__doc__ or "Anti-slop rule count ratchet")
    parser.add_argument("--report", action="store_true", help="Print per-rule counts as JSON.")
    args = parser.parse_args(argv)
    if args.report:
        counts = current_count(args.repo_root.resolve())
        if counts is None:
            return EXIT_EXTERNAL
        print(json.dumps(counts, indent=2, sort_keys=True))
        return EXIT_OK
    return run(
        args,
        label="anti-slop count ratchet",
        counter=current_count,
        scan_error="anti-slop scanners failed",
        regression_advice="Fix the new anti-slop findings.",
        introduced_by=_SCRIPT,
    )


if __name__ == "__main__":
    sys.exit(main())
