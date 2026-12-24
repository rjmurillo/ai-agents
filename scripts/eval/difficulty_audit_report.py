#!/usr/bin/env python3
"""Render the difficulty audit and file its follow-up issue (issue #8334).

Exit codes (AGENTS.md): this module has no entry point; `difficulty_audit.py` owns them.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, TypedDict

from difficulty_audit_core import THRESHOLD, AuditError
from model_watch_issues import MILESTONE_LIMIT, SEMVER_RE
from model_watch_run import run_command
from model_watch_values import tail_text

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from difficulty_audit_core import CorpusRow

    GhRun = Callable[[Sequence[str]], str]

TITLE_PREFIX = "Eval difficulty audit: saturated corpora on "
LABEL = "eval-difficulty-audit"
GH_TIMEOUT_S = 120
EXIT_EXTERNAL = 3
ISSUE_LIMIT = 1000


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
    left_out: list[str]
    incomplete: list[str]


def _rate(row: CorpusRow) -> str:
    return f"{row['first_try_passes'] / row['scored']:.1%}" if row["scored"] else "n/a"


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
        f"| Cases left out (they need a scaffold) | {len(report['left_out'])} |",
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
    source = (
        f"Judge: {report['judge_model']}. Claude Code {report['claude_version']}. "
        f"Cost ${report['cost_usd']:.2f}. Cases read at {report['commit'][:12]} "
        f"({report['started_at'][:10]})."
    )
    lines = [
        f"# Eval difficulty audit: {report['model']}, {report['started_at'][:10]}",
        "",
        "Each case ran cold: the model alone, with an empty plugin and no repository rules.",
        source,
        "",
        *(line for why in report["incomplete"] for line in (f"INCOMPLETE: {why}", "")),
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
    changes = {
        "Retired": report["retired"],
        "Hardened": report["hardened"],
        "Left out": report["left_out"],
    }
    for title, names in changes.items():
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
        AuditError: gh is missing, timed out, or exited non-zero (exit code 3).
    """
    done = run_command(["gh", *argv], GH_TIMEOUT_S)
    if done.returncode != 0:
        msg = f"gh {argv[0]} {argv[1]} exit {done.returncode}: {tail_text(done.stderr)}"
        raise AuditError(msg, EXIT_EXTERNAL)
    return str(done.stdout)


def issue_body(report: Report) -> str:
    """Write the follow-up issue: only the corpora that crossed the line, with their plans.

    Returns:
        The issue body.
    """
    rows = [row for row in report["corpora"] if row["corpus"] in report["crossed"]]
    count = f"{len(rows)} corpora crossed {THRESHOLD:.0%} first-try passes"
    source = f"the audit of {report['started_at'][:10]} (commit {report['commit'][:12]})"
    lines = [
        f"{count} on `{report['model']}` in {source}.",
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
        AuditError: A gh call failed, or the issue list is unreadable or truncated.
    """
    if report["incomplete"]:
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
        raise AuditError(msg, EXIT_EXTERNAL) from exc
    if len(titles) >= ISSUE_LIMIT:
        msg = f"issue list hit the {ISSUE_LIMIT} limit; dedupe is unsafe"
        raise AuditError(msg, EXIT_EXTERNAL)
    if title in titles:
        return f"not filed: this model has an issue; add there: {', '.join(report['crossed'])}"
    about = "An eval corpus the best model passes cold on the first try"
    gh(["label", "create", LABEL, "--force", "--color", "5319e7", "--description", about])
    body_path.write_text(issue_body(report), encoding="utf-8")
    create = ["issue", "create", "--title", title, "--body-file", str(body_path)]
    return gh([*create, "--label", LABEL, *_milestone(gh)]).strip()
