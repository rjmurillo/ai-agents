#!/usr/bin/env python3
"""Fail a pull request whose changed prose carries AI vernacular or banned words.

Issue #8342. The gate reads the Markdown lines a pull request adds or edits, and
the pull request body in CI. ``vernacular_rules.py`` picks the findings.
When this check fails, the ``Vernacular Suggestions`` workflow scans the same commit and
posts review suggestions.

Generated copies are out of scope: the fix belongs in the source, which is scanned.
``evals/`` and ``tests/`` hold sample text, so their README files are skipped too.
The scanner reads no code comments. The body of a GitHub App's pull request is skipped: an
App such as Dependabot writes its own body again, so an edit by hand does not last.

A human maintainer can apply the ``ci:skip-vernacular`` label when a finding is a
literal use. The scan still runs and prints its findings, but it exits 0.

Exit codes: 0 clean or bypassed, 1 findings, 2 usage, git, or rule-file error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path
from typing import NamedTuple, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.diff_line_scope import parse_changed_lines
from scripts.ci.vernacular_rules import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    ROOT,
    Tell,
    VernacularError,
    find_tells,
    load_banned_words,
    open_fence_line,
    source_lines,
)
from scripts.ci.vernacular_suggest import suggest_line
from scripts.github_core.api import sanitize_failure_detail
from scripts.maintenance.prune_branch_config import GitError, run_git

BYPASS_LABEL = "ci:skip-vernacular"
BODY = "pull request body"
_TEMPLATES = "templates/skills/"
_TEMPLATE_SUFFIX = ".SKILL.md.tmpl"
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


class Repository(TypedDict):
    """The part of a GitHub repository object that the scripts read."""

    full_name: str


class Branch(TypedDict):
    """The base or head of a pull request."""

    ref: str
    sha: str
    repo: Repository | None


class Label(TypedDict):
    """A pull request label."""

    name: str


class User(TypedDict):
    """An author. ``type`` is ``Bot`` for a GitHub App."""

    login: str
    type: str


class PullRequest(TypedDict):
    """The part of a GitHub pull request object that the scripts read."""

    number: int
    body: str | None
    base: Branch
    head: Branch
    user: User
    labels: list[Label]


class Finding(NamedTuple):
    """One finding, with the source text and the replacement for its anchor line."""

    path: str
    tell: Tell
    text: str
    suggestion: str | None


class Report(NamedTuple):
    """What a scan read and what it found."""

    findings: list[Finding]
    notices: list[str]
    files: int
    lines: int
    skipped: int


def _git(root: Path, *args: str) -> str:
    try:
        result = run_git(root, "-c", "core.quotePath=false", *args)
    except GitError as exc:
        raise VernacularError(EXIT_CONFIG, str(exc)) from exc
    if result.returncode:
        # Git quotes paths from the pull request, so its text must stay on one line.
        detail = sanitize_failure_detail(result.stderr)
        raise VernacularError(EXIT_CONFIG, f"git {args[0]} failed: {detail}")
    return result.stdout


def _templated_skills(root: Path, head: str) -> set[str]:
    # Read from the scanned commit, because the poster's checkout is the default branch.
    names = _git(root, "ls-tree", "--name-only", head, _TEMPLATES).splitlines()
    return {
        name.removeprefix(_TEMPLATES).removesuffix(_TEMPLATE_SUFFIX)
        for name in names
        if name.endswith(_TEMPLATE_SUFFIX)
    }


def in_scope(path: str, templated: set[str]) -> bool:
    """Decide whether *path* is authored prose rather than a copy or sample text.

    Args:
        path: The path from the repository root.
        templated: The skills whose ``SKILL.md`` is rendered from a template.

    Returns:
        True when the gate scans the file.
    """
    if not path.endswith(SUFFIXES) or path.startswith(_SKIPPED_PREFIXES):
        return False
    match path.split("/"):
        case ["src", "claude", "skills", name, "SKILL.md"] | [
            ".claude",
            "skills",
            name,
            "SKILL.md",
        ]:
            return name not in templated
    return True


def _merge(reports: list[Report], skipped: int = 0) -> Report:
    return Report(
        [finding for report in reports for finding in report.findings],
        [notice for report in reports for notice in report.notices],
        sum(report.files for report in reports),
        sum(report.lines for report in reports),
        sum(report.skipped for report in reports) + skipped,
    )


def scan_text(path: str, text: str, changed: set[int], banned: set[str]) -> Report:
    """Scan the *changed* lines of one text.

    Args:
        path: The name to report the text under.
        text: The whole text.
        changed: The 1-based numbers of the changed lines.
        banned: The banned words.

    Returns:
        The report for this text.
    """
    findings: list[Finding] = []
    notices: list[str] = []
    lines = source_lines(text)
    for number, group in groupby(find_tells(text, changed, banned), key=lambda tell: tell.line):
        tells = list(group)
        fixed = suggest_line(lines[number - 1], [(tell.column, tell.match) for tell in tells])
        for tell in tells:
            suggestion = fixed if tell.anchor == number else None
            findings.append(Finding(path, tell, lines[tell.anchor - 1], suggestion))
    opened = open_fence_line(text)
    hidden = sum(opened is not None and number > opened for number in changed)
    if hidden:
        notices.append(
            f"{path}: the code fence at line {opened} never closes, "
            f"so {hidden} changed line(s) after it went unscanned"
        )
    return Report(findings, notices, files=1, lines=len(changed), skipped=0)


def scan_diff(root: Path, base: str, head: str, banned: set[str]) -> Report:
    """Scan each authored prose file that *head* changed since it left *base*.

    Args:
        root: The checkout that holds both commits.
        base: The target branch.
        head: The commit to scan.
        banned: The banned words.

    Returns:
        One report for all the files.
    """
    diff = _git(root, "diff", "--unified=0", "--no-color", "--find-renames", f"{base}...{head}")
    prose = {
        path: changed
        for path, changed in sorted(parse_changed_lines(diff).items())
        if changed and path.endswith(SUFFIXES)
    }
    templated = _templated_skills(root, head)
    authored = [path for path in prose if in_scope(path, templated)]
    reports = [
        scan_text(path, _git(root, "show", f"{head}:{path}"), prose[path], banned)
        for path in authored
    ]
    return _merge(reports, skipped=len(prose) - len(authored))


def load_pull_request(event: Path) -> PullRequest:
    """Read the pull request from a GitHub event file.

    Returns:
        The ``pull_request`` object.

    Raises:
        VernacularError: Exit 2 when the file holds no usable pull request.
    """
    try:
        pull: PullRequest = json.loads(event.read_text(encoding="utf-8"))["pull_request"]
        pull["base"]["ref"], pull["head"]["sha"], pull["user"]["type"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        message = f"{event} is not a pull_request event: {exc!r}"
        raise VernacularError(EXIT_CONFIG, message) from exc
    return pull


def is_bypassed(pull: PullRequest) -> bool:
    """Look for the bypass label on the pull request. Case does not matter.

    Returns:
        True when the label is there.
    """
    return any(label["name"].lower() == BYPASS_LABEL for label in pull.get("labels") or [])


def _message(text: str) -> str:
    # Scanned prose must not start a workflow command of its own.
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _property(text: str) -> str:
    # GitHub decodes these two in a property such as `file=`, but not in a message.
    return _message(text).replace(":", "%3A").replace(",", "%2C")


def print_report(report: Report, *, bypassed: bool, annotate: bool) -> None:
    """Print each finding, each notice, and what the run read."""
    level = "notice" if bypassed else "error"
    for path, tell, _, suggestion in report.findings:
        print(f"{path}:{tell.line}:{tell.column}: {tell.kind}: {tell.match!r} ({tell.note})")
        if suggestion is not None:
            print(f"  suggestion: {suggestion.strip()}")
        if annotate:
            where = "" if path == BODY else f" file={_property(path)},line={tell.anchor}"
            detail = _message(f"{path} line {tell.line}: {tell.match!r}: {tell.note}")
            print(f"::{level}{where}::{detail}")
    for notice in report.notices:
        print(f"NOTICE: {notice}")
        if annotate:
            print(f"::warning::{_message(notice)}")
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
    kinds = Counter(item.tell.kind for item in report.findings)
    if kinds:
        print("By kind: " + ", ".join(f"{kind}={count}" for kind, count in sorted(kinds.items())))


def _scan_pull_request(pull: PullRequest, root: Path) -> Report:
    banned = load_banned_words()
    report = scan_diff(root, f"origin/{pull['base']['ref']}", pull["head"]["sha"], banned)
    body = pull.get("body") or ""
    if body and pull["user"]["type"] == "Bot":
        notice = f"the {BODY} went unscanned, because its author is a GitHub App"
        return report._replace(notices=[*report.notices, notice])
    if not body:
        return report
    every_line = set(range(1, len(source_lines(body)) + 1))
    return _merge([scan_text(BODY, body, every_line, banned), report])


def main(argv: list[str] | None = None) -> int:
    """Run the gate.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(description="Scan changed prose for AI vernacular")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base-ref", help="Scan HEAD against this ref")
    source.add_argument("--event", type=Path, help="GitHub pull_request event file")
    parser.add_argument("--head-ref", default="HEAD", help="Ref to scan with --base-ref")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    args = parser.parse_args(argv)

    bypassed = False
    try:
        if args.event:
            pull = load_pull_request(args.event)
            report, bypassed = _scan_pull_request(pull, args.repo_root), is_bypassed(pull)
        else:
            report = scan_diff(args.repo_root, args.base_ref, args.head_ref, load_banned_words())
    except VernacularError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.code
    print_report(report, bypassed=bypassed, annotate=args.event is not None)
    return EXIT_LOGIC if report.findings and not bypassed else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
