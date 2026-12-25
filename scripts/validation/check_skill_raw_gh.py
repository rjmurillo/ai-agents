"""Fail when a shipped SKILL.md tells an agent to run raw ``gh``.

Issue #7865. ``AGENTS.md`` bans raw ``gh`` when a github skill script exists,
yet shipped skills told agents to run ``gh pr view`` or ``gh pr list``.
Agents follow the skill text, so every run broke the repository rule.

What counts as an instruction
-----------------------------
``gh pr``, ``gh issue``, or ``gh api`` inside an inline code span or a fenced
code block of ``src/claude/skills/<name>/SKILL.md``. Plain prose that names a
command is not an instruction. The other vendor trees are generated from this
one, and ``build_all.py --check`` holds them equal, so they are not scanned.

Not covered: ``references/*.md`` files, other ``gh`` subcommands, a flag other
than ``-R`` or ``--repo`` before the subcommand, a four-space indented code block,
and a command split over a line break (a wrapped code span, or a trailing
backslash in a fence). A reviewer still owns those.

Allowlist
---------
``ALLOWED`` names the exact text around each permitted command, with a reason.
Two kinds qualify: a line that forbids the command, and a read that no github
skill script returns. An entry excuses only a command inside its own text, so a
second command on the same line still fails. An entry that matches nothing
fails the gate, so the list cannot outlive the text it excuses.

EXIT CODES (ADR-035):
  0 - no finding, OR no shipped SKILL.md is present (a vendored install)
  1 - at least one raw gh instruction, or a stale allowlist entry
  2 - configuration error (bad repo root, or an unreadable SKILL.md)
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import NamedTuple

EXIT_OK = 0
EXIT_FINDING = 1
EXIT_CONFIG = 2

SKILLS_ROOT = Path("src") / "claude" / "skills"

_RAW_GH_RE = re.compile(r"\bgh(?:\s+(?:-R|--repo)[\s=]\S+)?\s+(?:pr|issue|api)\b[^`|]*")
_CODE_SPAN_RE = re.compile(r"(?<!`)(?P<ticks>`+)(?!`)(?P<code>.+?)(?<!`)(?P=ticks)(?!`)")
# A fence can open on a list line, as in "- ```bash" or "1. ```bash".
_FENCE_RE = re.compile(
    r"^[ \t>]*(?P<item>(?:(?:[-*+]|\d+[.)])[ \t]+)*)(?P<fence>`{3,}|~{3,})(?P<rest>.*)$"
)


class Allowed(NamedTuple):
    """One permitted command: the skill, the exact text around it, and why."""

    skill: str
    text: str
    reason: str


class Finding(NamedTuple):
    """One raw gh instruction in a shipped skill."""

    skill: str
    line: int
    command: str


_FORBIDS = "the line forbids the command"
ALLOWED: tuple[Allowed, ...] = (
    Allowed("github", "`gh issue create` itself, so a label failure creates no issue.", _FORBIDS),
    Allowed("github", "raw `gh issue create`, and workflow steps", _FORBIDS),
    Allowed("github", "| Raw `gh pr view` |", _FORBIDS),
    Allowed("github", "| Raw `gh api` for comments |", _FORBIDS),
    Allowed("github", "| Raw `gh api graphql` for `addSubIssue`,", _FORBIDS),
    Allowed(
        "git-advanced-workflows",
        "`gh pr list --state all --json number,state,headRefName,headRefOid`",
        "get_pull_requests.py returns no head commit SHA",
    ),
)


def _closes(marker: re.Match[str], fence: str) -> bool:
    same_character = marker["fence"][0] == fence[0]
    bare = not marker["item"] and not marker["rest"].strip()
    return same_character and len(marker["fence"]) >= len(fence) and bare


class Command(NamedTuple):
    """One raw gh command in code, and where it starts."""

    number: int
    text: str
    column: int
    line: str


def raw_gh_commands(text: str) -> list[Command]:
    """Find each raw gh command in a code span or a fenced block.

    Returns:
        The commands in reading order.
    """
    found: list[Command] = []
    fence = ""
    for number, line in enumerate(text.splitlines(), 1):
        marker = _FENCE_RE.match(line)
        if marker and not fence:
            # A backtick fence cannot carry a backtick in its info string, so
            # such a line is an inline code span, not an opening fence.
            if marker["fence"][0] == "~" or "`" not in marker["rest"]:
                fence = marker["fence"]
                continue
        elif marker and _closes(marker, fence):
            fence = ""
            continue
        spans = [(0, line)]
        if not fence:
            spans = [(m.start("code"), m["code"]) for m in _CODE_SPAN_RE.finditer(line)]
        found.extend(
            Command(number, match.group(0).strip(), start + match.start(), line)
            for start, code in spans
            for match in _RAW_GH_RE.finditer(code)
        )
    return found


def _excuses(entry: Allowed, line: str, column: int) -> bool:
    """Check that the entry's text appears in the line and covers the column.

    Returns:
        True when the entry excuses the command at that column.
    """
    spans = re.finditer(re.escape(entry.text), line)
    return any(span.start() <= column < span.end() for span in spans)


def collect_findings(
    skills_root: Path, allowed: tuple[Allowed, ...] = ALLOWED
) -> tuple[int, list[Finding], list[Allowed]]:
    """Scan every shipped SKILL.md.

    Returns:
        The examined file count, the findings, and the stale allowlist entries.
    """
    findings: list[Finding] = []
    used: set[Allowed] = set()
    skills: set[str] = set()
    for path in sorted(skills_root.glob("*/SKILL.md")):
        skill = path.parent.name
        skills.add(skill)
        for command in raw_gh_commands(path.read_text(encoding="utf-8")):
            excuse = next(
                (
                    a
                    for a in allowed
                    if a.skill == skill and _excuses(a, command.line, command.column)
                ),
                None,
            )
            if excuse is None:
                findings.append(Finding(skill, command.number, command.text))
            else:
                used.add(excuse)
    # A partial tree (a test fixture, a trimmed checkout) proves nothing about
    # an entry whose skill is not there.
    stale = [a for a in allowed if a.skill in skills and a not in used]
    return len(skills), findings, stale


def format_report(count: int, findings: list[Finding], stale: list[Allowed]) -> str:
    """Render the examined count, each finding, and each stale entry.

    Returns:
        The report text, one line per finding or stale entry.
    """
    header = f"{len(findings)} raw gh instruction(s) in {count} shipped SKILL.md file(s)."
    if not findings and not stale:
        return f"[PASS] {header}"
    lines = [f"[FAIL] {header}"]
    for finding in findings:
        location = (SKILLS_ROOT / finding.skill / "SKILL.md").as_posix()
        lines.append(f"  {location}:{finding.line}: `{finding.command}`")
    if findings:
        lines.append(
            "  Name the github skill script instead (skills/github/SKILL.md lists them), "
            "in templates/skills/<name>.SKILL.md.tmpl, then run build_all.py. If no script "
            "returns the data, add the line to ALLOWED with that reason."
        )
    lines.extend(
        f"  stale ALLOWED entry for {entry.skill}: {entry.text!r} excused no command; remove it."
        for entry in stale
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the gate from the command line.

    Returns:
        An ADR-035 exit code.
    """
    parser = argparse.ArgumentParser(
        description="Fail when a shipped SKILL.md tells an agent to run raw gh."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="Repository root (defaults to the script's grandparent).",
    )
    repo_root: Path = parser.parse_args(argv).repo_root

    if not repo_root.is_dir():
        print(f"[FAIL] repo root not found: {repo_root}", file=sys.stderr)
        return EXIT_CONFIG
    if not (repo_root / SKILLS_ROOT).is_dir():
        print(f"[SKIP] {SKILLS_ROOT.as_posix()} not present; 0 SKILL.md files examined.")
        return EXIT_OK
    try:
        count, findings, stale = collect_findings(repo_root / SKILLS_ROOT)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"[FAIL] cannot read a SKILL.md: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if not count:
        print(f"[SKIP] {SKILLS_ROOT.as_posix()} holds no SKILL.md; 0 files examined.")
        return EXIT_OK
    print(format_report(count, findings, stale))
    return EXIT_FINDING if findings or stale else EXIT_OK


def validate_skill_raw_gh(repo_root: Path) -> bool:
    """Run the gate for the pre-PR sequence.

    Returns:
        False on a finding, a stale entry, or a config error.
    """
    return main(["--repo-root", str(repo_root)]) == EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
