#!/usr/bin/env python3
"""Check design review files for blocking verdicts that should prevent merge.

Parses DESIGN-REVIEW-*.md files in .project-toolkit/architecture/ for blocking
verdicts. Supports both YAML frontmatter and markdown header formats.
ADR-051 limits the block to NEEDS_CHANGES or BLOCKED at priority P0 or P1. Every
other review is advisory: the gate reports it and lets the merge go on.

A flat reader reads each field that is one plain word on one line. A priority that it
cannot read counts as P0. If it cannot read the status, a FAIL or REJECTED that it finds
counts as BLOCKED. A review that this lets through gets a second look, which reads any YAML
spelling, such as a tag or a list, and can only add a block. There, a status that nobody can
read counts as BLOCKED. In a frontmatter that does not load as a YAML mapping, a blocking
verdict anywhere in it can count, unless the status and each key are plain. An unknown word,
such as a misspelling, passes.

Exit codes (ADR-035):
    0 - All reviews pass (no blocking verdicts)
    1 - Blocking verdicts found
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from glob import glob
from typing import TextIO

workspace = os.environ.get(
    "GITHUB_WORKSPACE",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
)
sys.path.insert(0, workspace)

from scripts.ai_review_common import write_output  # noqa: E402
from scripts.design_review_fields import (  # noqa: E402
    find_field,
    parse_yaml_frontmatter,
    read_field,
)

# ADR-051, "CI Gate Logic": a verdict blocks merge only at one of these priorities
BLOCKING_VERDICTS = frozenset({"NEEDS_CHANGES", "BLOCKED"})
BLOCKING_PRIORITIES = frozenset({"P0", "P1"})

# Verdicts that ask for changes but that ADR-051 does not let block
ADVISORY_VERDICTS = frozenset({"FAIL", "REJECTED"})

# Verdicts that pass the gate
PASSING_VERDICTS = frozenset(
    {
        "PASS",
        "APPROVED",
        "CONCERNS",
        "NEEDS_ADR",
        "WARNING",
        "COMPLETE",
    }
)

# Shown when nobody can read the status. A status is in upper case, so none equals it.
UNREADABLE = "(unreadable)"

# CI cannot start a skill, so the gate names the work and lets the review pass
NEEDS_ADR_NEXT_STEP = (
    "NEEDS_ADR does not block. Next: run adr-generator, then adr-review, "
    "update the review, and continue."
)

# Patterns for markdown header fields
_VERDICT_RE = re.compile(
    r"\*{2}(?:Verdict|VERDICT)\*{2}\s*:\s*\[?\s*(\w+)",
    re.IGNORECASE,
)
_STATUS_RE = re.compile(
    r"\*{2}Status\*{2}\s*:\s*\[?\s*(\w+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ReviewResult:
    """Parsed result from a single design review file."""

    file_path: str
    verdict: str
    priority: str | None
    is_blocking: bool
    unreadable: tuple[str, ...] = ()

    @property
    def is_advisory(self) -> bool:
        """Tell if the review asks for changes but does not block merge."""
        return not self.is_blocking and self.verdict in (
            BLOCKING_VERDICTS | ADVISORY_VERDICTS | {UNREADABLE}
        )


def extract_verdict(content: str) -> str:
    """Extract the verdict from a design review file.

    Checks YAML frontmatter first, then falls back to markdown headers.
    Returns the normalized verdict string or empty string if not found.
    """
    frontmatter = parse_yaml_frontmatter(content)
    if frontmatter.get("status"):
        return frontmatter["status"].upper()
    return extract_body_verdict(content)


def extract_body_verdict(content: str) -> str:
    """Extract the verdict from the markdown headers.

    Returns:
        The verdict in upper case, or an empty string when the headers have none.
    """
    for pattern in (_VERDICT_RE, _STATUS_RE):
        match = pattern.search(content)
        if match:
            return match.group(1).upper()

    return ""


def can_block_at(priority: str | None) -> bool:
    """Tell if ADR-051 lets a review block at a priority.

    Returns:
        True for P0, for P1, and for ``None``, a priority that nobody can read.
    """
    return priority is None or priority in BLOCKING_PRIORITIES


def take_second_look(content: str) -> tuple[str, str | None, bool]:
    """Judge a review in any YAML spelling.

    A review without a status takes the verdict of its body, unless ``find_field`` takes
    an advisory or a blocking verdict from elsewhere in the frontmatter. A status that nobody
    can read counts as BLOCKED. A priority that it cannot read as one word counts as P0.

    Returns:
        The verdict, the priority when it is readable, and whether the review blocks.
    """
    status = find_field(content, "status")
    verdict = UNREADABLE
    if status is not None:
        known = [
            word
            for group in (BLOCKING_VERDICTS, ADVISORY_VERDICTS)
            for word in status.words
            if word in group
        ]
        verdict = known[0] if known else status.text or extract_body_verdict(content)

    priority = find_field(content, "priority")
    level = None
    if priority is not None:
        urgent = [word for word in priority.words if word in BLOCKING_PRIORITIES]
        if urgent:
            level = urgent[0]
        elif re.fullmatch(r"\w+", priority.text) or not (priority.text or priority.words):
            level = priority.text
    return verdict, level, verdict in BLOCKING_VERDICTS | {UNREADABLE} and can_block_at(level)


def check_review_file(file_path: str) -> ReviewResult:
    """Parse a single design review file and determine if it blocks merge.

    Only the frontmatter holds a priority, so a review without one is advisory. The
    verdict can come from the body when the frontmatter has a priority but no status.
    An advisory verdict needs a status that the gate can read: a body that says
    REJECTED must not hide a frontmatter that says NEEDS_CHANGES.

    The flat reader decides first. Each review that it lets through gets a second look.
    """
    with open(file_path, encoding="utf-8") as f:
        content = f.read()

    verdict = extract_verdict(content)
    fields = {name: read_field(content, name) for name in ("status", "priority")}
    priority = fields["priority"]
    can_block = BLOCKING_VERDICTS
    if fields["status"] is None:
        can_block |= ADVISORY_VERDICTS
    is_blocking = verdict in can_block and can_block_at(priority)
    unreadable = {name for name, value in fields.items() if value is None}
    if not is_blocking:
        flat_verdict, flat_priority = verdict, priority
        verdict, priority, is_blocking = take_second_look(content)
        # A verdict that the flat reader took keeps its note on a priority it cannot read
        if not is_blocking and verdict != flat_verdict:
            unreadable.clear()
        # A field that the two readers see differently is a cause of the block
        if is_blocking and verdict != flat_verdict:
            unreadable.add("status")
        if priority is None or (is_blocking and priority != flat_priority):
            unreadable.add("priority")

    return ReviewResult(
        file_path=file_path,
        verdict=verdict,
        priority=priority,
        is_blocking=is_blocking,
        unreadable=tuple(sorted(unreadable, reverse=True)),
    )


def find_design_reviews(base_dir: str) -> list[str]:
    """Find all DESIGN-REVIEW-*.md files in the architecture directory."""
    pattern = os.path.join(base_dir, ".project-toolkit", "architecture", "DESIGN-REVIEW-*.md")
    return sorted(glob(pattern))


def run_gate(
    base_dir: str,
    output: TextIO = sys.stdout,
) -> int:
    """Run the synthesis panel gate check.

    Returns 0 if all reviews pass, 1 if any blocking verdicts found.
    """
    review_files = find_design_reviews(base_dir)

    if not review_files:
        output.write("No design review files found. Gate passes.\n")
        write_output("gate_result", "PASS")
        write_output("blocking_count", "0")
        return 0

    results = [check_review_file(f) for f in review_files]
    blocking = [r for r in results if r.is_blocking]
    advisory = [r for r in results if r.is_advisory]

    output.write(f"Found {len(results)} design review file(s).\n")
    for r in results:
        status = "BLOCKED" if r.is_blocking else "ADVISORY" if r.is_advisory else "OK"
        relative = os.path.relpath(r.file_path, base_dir)
        output.write(f"  [{status}] {relative}: {r.verdict or 'NO_VERDICT'}\n")
        if r.verdict == "NEEDS_ADR":
            output.write(f"    {NEEDS_ADR_NEXT_STEP}\n")
        if r.is_blocking and r.unreadable:
            output.write(
                f"    The gate cannot read the {' or the '.join(r.unreadable)}. Write each on "
                "one plain line, such as priority: P1. Write each key once, in lower case, at "
                "column 1, without quotes. If the frontmatter does not load as a YAML mapping, "
                "a blocking verdict anywhere in it can count.\n"
            )
        if r.is_advisory:
            shown = "cannot be read" if "priority" in r.unreadable else r.priority or "not set"
            output.write(
                f"    Does not block (priority: {shown}). ADR-051 blocks "
                "only NEEDS_CHANGES or BLOCKED at P0 or P1.\n"
            )

    write_output("gate_result", "FAIL" if blocking else "PASS")
    write_output("blocking_count", str(len(blocking)))

    if blocking:
        output.write(f"\n{len(blocking)} blocking review(s) found:\n")
        for r in blocking:
            relative = os.path.relpath(r.file_path, base_dir)
            output.write(f"  - {relative} ({r.verdict})\n")
        output.write("\nResolve blocking reviews before merging.\n")
        return 1

    if advisory:
        output.write(f"\nNo review blocks. {len(advisory)} advisory review(s) ask for changes.\n")
        return 0

    output.write("\nAll design reviews pass. Gate approved.\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Check design review files for blocking verdicts.",
    )
    parser.add_argument(
        "--base-dir",
        default=os.environ.get(
            "GITHUB_WORKSPACE",
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
        ),
        help="Repository root directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    return run_gate(args.base_dir)


if __name__ == "__main__":
    sys.exit(main())
