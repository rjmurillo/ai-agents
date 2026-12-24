#!/usr/bin/env python3
"""Render the difficulty audit and file its follow-up issue (issue #8334).

Exit codes (AGENTS.md): this module has no entry point; `difficulty_audit.py` owns them.
"""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, NotRequired, TypedDict

from _difficulty_audit_core import THRESHOLD
from model_watch_issues import MILESTONE_LIMIT, SEMVER_RE

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from _difficulty_audit_core import CorpusRow

    GhRun = Callable[[Sequence[str]], str]

TITLE_PREFIX = "Eval difficulty audit: saturated corpora on "
LABEL = "eval-difficulty-audit"
GH_TIMEOUT_S = 120
ISSUE_LIMIT = 1000


class IssueError(Exception):
    """A GitHub call failed or returned something unreadable (exit code 3)."""


class Report(TypedDict):
    """The `report.json` shape."""

    schema: int
    model: str
    judge_model: str
    claude_version: str
    started_at: str
    commit: str
    threshold: float
    cost_usd: float
    corpora: list[CorpusRow]
    crossed: list[str]
    retired: list[str]
    hardened: list[str]
    incomplete: NotRequired[list[str]]


def _rate(row: CorpusRow) -> str:
    return "n/a" if row["rate"] is None else f"{row['rate']:.1%}"


def _count(rows: Sequence[CorpusRow], action: str) -> int:
    return sum(1 for row in rows for item in row["plan"] if item["action"] == action)


def _summary(report: Report) -> list[str]:
    rows = report["corpora"]
    scored = sum(r["scored"] for r in rows)
    passes = sum(r["first_try_passes"] for r in rows)
    rate = f"{passes / scored:.1%}" if scored else "n/a"
    missing = sum(r["errored"] + r["not_run"] for r in rows)
    saturated = sum(r["saturated"] for r in rows)
    return [
        "| Measure | Value |",
        "|---|---|",
        f"| Active corpora | {len(rows)} |",
        f"| Active cases | {sum(r['cases'] for r in rows)} |",
        f"| First-try passes over scored cases | {passes} of {scored} ({rate}) |",
        f"| Cases with no score (errored or not run) | {missing} |",
        f"| Corpora above {report['threshold']:.0%} | {saturated} |",
        f"| Cases retired | {len(report['retired'])} |",
        f"| Cases hardened | {len(report['hardened'])} |",
        f"| Planned: retire | {_count(rows, 'retire')} |",
        f"| Planned: harden | {_count(rows, 'harden')} |",
    ]


def _plan_section(row: CorpusRow) -> list[str]:
    head = f"### {row['corpus']}: {row['first_try_passes']} of {row['scored']} ({_rate(row)})"
    lines = [head, "", "| Case | Action | Cold passes | Reason |", "|---|---|---|---|"]
    for item in row["plan"]:
        cold = f"{item['cold_passes']} of {item['cold_runs']}"
        lines.append(f"| `{item['case']}` | {item['action']} | {cold} | {item['reason']} |")
    return [*lines, ""]


def render(report: Report) -> str:
    """Render the audit as Markdown.

    Returns:
        The report text, ending in a newline.
    """
    rows = report["corpora"]
    lines = [
        f"# Eval difficulty audit: {report['model']}, {report['started_at'][:10]}",
        "",
        "Each case ran cold: the model alone, with an empty plugin and no repository rules.",
        f"Judge: {report['judge_model']}. Claude Code {report['claude_version']}. "
        f"Cost ${report['cost_usd']:.2f}. Cases read at {report['commit'][:12]} "
        f"({report['started_at'][:10]}).",
        "",
        *(line for why in report.get("incomplete", []) for line in (f"INCOMPLETE: {why}", "")),
        "## Summary",
        "",
        *_summary(report),
        "",
        "## Hardening plan",
        "",
    ]
    planned = [row for row in rows if row["saturated"]]
    if not planned:
        lines += [f"No corpus is above {report['threshold']:.0%}.", ""]
    for row in planned:
        lines += _plan_section(row)
    for title, names in (("Retired", report["retired"]), ("Hardened", report["hardened"])):
        if names:
            lines += [f"## {title} cases", "", *(f"- `{name}`" for name in names), ""]
    lines += [
        "## First-try rate per corpus",
        "",
        "| Corpus | Cases | Scored | First-try passes | Rate |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        cells = (row["cases"], row["scored"], row["first_try_passes"], _rate(row))
        lines.append(f"| `{row['corpus']}` | {' | '.join(str(c) for c in cells)} |")
    return "\n".join(lines) + "\n"


def run_gh(argv: Sequence[str]) -> str:
    """Run one `gh` command.

    Returns:
        Its stdout.

    Raises:
        IssueError: gh is missing, timed out, or exited non-zero.
    """
    try:
        done = subprocess.run(
            ["gh", *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GH_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        msg = f"gh {argv[0]} {argv[1]}: {exc}"
        raise IssueError(msg) from exc
    if done.returncode != 0:
        msg = f"gh {argv[0]} {argv[1]} exit {done.returncode}: {done.stderr.strip()[-300:]}"
        raise IssueError(msg)
    return done.stdout


def issue_body(report: Report) -> str:
    """Write the follow-up issue: only the corpora that crossed the line, with their plans.

    Returns:
        The issue body.
    """
    rows = [row for row in report["corpora"] if row["corpus"] in report["crossed"]]
    lines = [
        f"{len(rows)} corpora crossed {THRESHOLD:.0%} first-try passes on `{report['model']}` "
        f"in the audit of {report['started_at'][:10]} (commit {report['commit'][:12]}).",
        "Each needs harder variants from real failures, negative controls, or retirement.",
        "",
    ]
    for row in rows:
        lines += _plan_section(row)
    lines.append("Rules and commands: `evals/difficulty-audit/README.md`.")
    return "\n".join(lines) + "\n"


def _milestone(gh: GhRun) -> list[str]:
    """Find the latest open semantic version milestone, as the model watch does.

    Returns:
        The `gh issue create` arguments, empty when no such milestone is open.
    """
    endpoint = f"repos/{{owner}}/{{repo}}/milestones?state=open&per_page={MILESTONE_LIMIT}"
    titles = gh(["api", endpoint, "--paginate", "--jq", ".[].title"]).split("\n")
    found = [t.strip() for t in titles if SEMVER_RE.match(t.strip())]
    if not found:
        return []
    return ["--milestone", max(found, key=lambda t: [int(n) for n in t.lstrip("v").split(".")])]


def file_follow_up(report: Report, body_path: Path, gh: GhRun = run_gh) -> str:
    """File one follow-up issue per audited model, unless that model already has one.

    Returns:
        The new issue URL, or the reason no issue was filed.

    Raises:
        IssueError: A gh call failed, or the issue list is unreadable or truncated.
    """
    if report.get("incomplete"):
        return "not filed: the audit is incomplete"
    if not report["crossed"]:
        return "not filed: no corpus crossed the line"
    title = f"{TITLE_PREFIX}{report['model']}"
    listing = ["issue", "list", "--label", LABEL, "--state", "all"]
    out = gh([*listing, "--limit", str(ISSUE_LIMIT), "--json", "title"])
    try:
        titles = [str(item["title"]) for item in json.loads(out)]
    except (ValueError, TypeError, KeyError) as exc:
        msg = f"gh issue list returned malformed JSON: {exc}"
        raise IssueError(msg) from exc
    if len(titles) >= ISSUE_LIMIT:
        msg = f"issue list hit the {ISSUE_LIMIT} limit; dedupe is unsafe"
        raise IssueError(msg)
    if title in titles:
        return f"not filed: this model has an issue; add there: {', '.join(report['crossed'])}"
    about = "An eval corpus the best model passes cold on the first try"
    gh(["label", "create", LABEL, "--force", "--color", "5319e7", "--description", about])
    body_path.write_text(issue_body(report), encoding="utf-8")
    create = ["issue", "create", "--title", title, "--body-file", str(body_path)]
    return gh([*create, "--label", LABEL, *_milestone(gh)]).strip()
