#!/usr/bin/env python3
"""Check design review files for blocking verdicts that should prevent merge.

Parses DESIGN-REVIEW-*.md files in .project-toolkit/architecture/ for blocking
verdicts. Supports both YAML frontmatter and markdown header formats.
ADR-051 limits the block to NEEDS_CHANGES or BLOCKED at priority P0 or P1. Every
other review is advisory: the gate reports it and lets the merge go on.

A flat reader reads each field that is one plain word on one line. A priority that it
cannot read counts as P0. If it cannot read the status, a FAIL or REJECTED that it finds
counts as BLOCKED. If that does not block, PyYAML reads both fields, so a tag, an anchor
or a flow mapping cannot hide a verdict. A status that PyYAML cannot read either counts
as BLOCKED, unless its line starts with a verdict that does not block. In YAML that
loads, an unknown word, such as a misspelling, passes.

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
from typing import Any, TextIO

import yaml

workspace = os.environ.get(
    "GITHUB_WORKSPACE",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
)
sys.path.insert(0, workspace)

from scripts.ai_review_common import write_output  # noqa: E402
from scripts.hook_utilities.frontmatter_block import parse_frontmatter, split_frontmatter  # noqa: E402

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

# CI cannot start a skill, so the gate names the work and lets the review pass
NEEDS_ADR_NEXT_STEP = (
    "NEEDS_ADR does not block. Next: run adr-generator, then adr-review, "
    "update the review, and continue."
)

# An unindented frontmatter line that the flat reader understands
_PLAIN_KEY_RE = re.compile(r"([\w .-]+?)\s*:")

# What can stand before the first word of a status: a YAML tag, an anchor, punctuation
_BEFORE_FIRST_WORD_RE = re.compile(r"^(?:[!&]\S*\s+)*\W*")

# Patterns for markdown header fields
_VERDICT_RE = re.compile(
    r"\*{2}(?:Verdict|VERDICT)\*{2}\s*:\s*\[?\s*(\w+)",
    re.IGNORECASE,
)
_STATUS_RE = re.compile(
    r"\*{2}Status\*{2}\s*:\s*\[?\s*(\w+)",
    re.IGNORECASE,
)


class _TextLoader(yaml.SafeLoader):  # type: ignore[misc]  # yaml is untyped here
    """Load each scalar as its text, whatever its tag says.

    So an unknown tag or an impossible date elsewhere in the block cannot stop the
    load. Only the merge key ``<<`` keeps its meaning.
    """

    yaml_implicit_resolvers = {"<": yaml.SafeLoader.yaml_implicit_resolvers["<"]}
    yaml_constructors: dict[str, Any] = {}
    yaml_multi_constructors: dict[str, Any] = {}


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
        return not self.is_blocking and self.verdict in BLOCKING_VERDICTS | ADVISORY_VERDICTS


def read_scalar(raw: str) -> str:
    """Read the text of one YAML value without its quotes or trailing comment.

    Text after a closing quote is ignored, so it cannot hide the verdict. A quote
    without an end stays in the value. In a plain value, a ``#`` starts a
    comment only at the start or after a space: ``a#b`` stays whole.

    Returns:
        The value without the spaces around it or inside its quotes.
    """
    value = raw.strip()
    quote = value[:1]
    if quote in {'"', "'"}:
        inner, closing, _ = value[1:].partition(quote)
        if closing:
            return inner.strip()
    return re.split(r"(?:^|\s)#", value, maxsplit=1)[0].strip()


def parse_yaml_frontmatter(content: str) -> dict[str, str]:
    """Extract key-value pairs from YAML frontmatter with a flat parser.

    The block comes from ``scripts/hook_utilities/frontmatter_block.py`` and only
    its raw text is read here, so a block that is not valid YAML still has values.
    ``read_scalar`` drops the quotes and the comment: with them,
    ``"NEEDS_CHANGES"`` matched no blocking verdict and passed.
    """
    block = split_frontmatter(content)
    if not block.found:
        return {}
    result: dict[str, str] = {}
    for line in block.raw.splitlines():
        if ":" in line and not line.startswith(" ") and not line.startswith("-"):
            key, _, value = line.partition(":")
            result[key.strip()] = read_scalar(value)
    return result


def _plain_keys(lines: list[str]) -> list[str] | None:
    """Name the key of each line, with ``""`` for a line that continues another.

    Returns:
        One key for each line, or ``None`` when a key needs a real YAML parser.
    """
    if lines and lines[0][0] in " \t":
        return None
    keys: list[str] = []
    for line in lines:
        key = _PLAIN_KEY_RE.match(line)
        if line[0] in " \t-":
            keys.append("")
        elif key is None:
            return None
        else:
            keys.append(key.group(1))
    return keys


def read_field(content: str, name: str) -> str | None:
    """Read one frontmatter field, or tell that it needs a real YAML parser.

    This reader accepts only ``<name>: <one word>`` on one line, with optional quotes
    or a comment. Tags, anchors, escapes, a value on the next
    line, a repeated key, a quoted key and an indented block are valid YAML that it
    cannot read.

    Returns:
        The value in upper case, ``""`` when none is set, or ``None`` when this
        reader cannot read it.
    """
    block = split_frontmatter(content)
    if not block.found:
        return ""
    lines = [
        line
        for line in block.raw.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    keys = _plain_keys(lines)
    if keys is None or keys.count(name) > 1:
        return None
    if name not in keys:
        return ""
    index = keys.index(name)
    value = read_scalar(lines[index].partition(":")[2])
    if not value and not "".join(lines[index + 1 : index + 2]).startswith((" ", "\t")):
        return ""
    return value.upper() if re.fullmatch(r"\w+", value) else None


def read_yaml_field(content: str, name: str) -> str | None:
    """Read one frontmatter field with PyYAML.

    Returns:
        The text in upper case, ``""`` when the field is absent, or ``None`` when the
        block does not load or the field is not a scalar.
    """
    block = parse_frontmatter(content, yaml, loader=_TextLoader)
    value = (block.metadata or {}).get(name, "") if block.ok else None
    return value.strip().upper() if isinstance(value, str) else None


def extract_verdict(content: str) -> str:
    """Extract the verdict from a design review file.

    Checks YAML frontmatter first, then falls back to markdown headers.
    Returns the normalized verdict string or empty string if not found.
    """
    frontmatter = parse_yaml_frontmatter(content)
    if frontmatter.get("status"):
        return frontmatter["status"].upper()

    for pattern in (_VERDICT_RE, _STATUS_RE):
        match = pattern.search(content)
        if match:
            return match.group(1).upper()

    return ""


def judge_with_yaml(content: str, flat_priority: str | None) -> tuple[str, bool]:
    """Judge a review whose status the flat reader cannot read.

    When PyYAML cannot read the status either, the review blocks unless the status
    line starts with a verdict that does not block. ``flat_priority`` counts only when
    PyYAML cannot read the priority, and a priority that neither can read counts as P0.

    Returns:
        The verdict, or ``""`` when none is found, and whether it blocks merge.
    """
    status = read_yaml_field(content, "status")
    priority = read_yaml_field(content, "priority")
    if priority is None:
        priority = flat_priority
    text = parse_yaml_frontmatter(content).get("status", "") if status is None else status
    text = text.upper()
    word = re.split(r"\W", _BEFORE_FIRST_WORD_RE.sub("", text), maxsplit=1)[0]
    names_block = word in BLOCKING_VERDICTS or (
        status is None and word not in PASSING_VERDICTS | ADVISORY_VERDICTS
    )
    blocks_at_priority = (
        priority is None
        or priority in BLOCKING_PRIORITIES
        or re.fullmatch(r"\w*", priority) is None
    )
    return word if word in BLOCKING_VERDICTS else text, names_block and blocks_at_priority


def check_review_file(file_path: str) -> ReviewResult:
    """Parse a single design review file and determine if it blocks merge.

    Only the frontmatter holds a priority, so a review without one is advisory. The
    verdict can come from the body when the frontmatter has a priority but no status.
    An advisory verdict needs a status that the gate can read: a body that says
    REJECTED must not hide a frontmatter that says NEEDS_CHANGES.

    PyYAML has the last word on a status that the flat reader cannot read, and it can
    only add a block.
    """
    with open(file_path, encoding="utf-8") as f:
        content = f.read()

    verdict = extract_verdict(content)
    fields = {name: read_field(content, name) for name in ("status", "priority")}
    priority = fields["priority"]
    can_block = BLOCKING_VERDICTS
    if fields["status"] is None:
        can_block |= ADVISORY_VERDICTS
    is_blocking = verdict in can_block and (priority is None or priority in BLOCKING_PRIORITIES)
    if fields["status"] is None and not is_blocking:
        yaml_verdict, is_blocking = judge_with_yaml(content, priority)
        verdict = yaml_verdict or verdict

    return ReviewResult(
        file_path=file_path,
        verdict=verdict,
        priority=priority,
        is_blocking=is_blocking,
        unreadable=tuple(name for name, value in fields.items() if value is None),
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
                "one plain line, such as priority: P1. Start each key at column 1, without "
                "quotes.\n"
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
