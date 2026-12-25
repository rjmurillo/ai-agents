#!/usr/bin/env python3
"""Render the report of `rule_survival.py` as Markdown (issue #8469). No file is read or written.

Exit codes (AGENTS.md): this module has no entry point; `rule_survival.py` owns them.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from rule_survival_core import NOT_RUN, PROTECTED, UNKNOWN, UNPROTECTED, WHOLE_SKILL

if TYPE_CHECKING:
    from rule_survival_passes import JsonDict


def _cells(row: JsonDict) -> str:
    cases = row["protective_cases"] or row["confirm_cases"]
    drop = ""
    if row["drop"] is not None:
        drop = f"{row['drop']:+.2f}"
    return f"{row['status']} | {drop} | {', '.join(cases)} | {row['reason']}"


def render(report: JsonDict) -> str:
    """Render the report as Markdown.

    Returns:
        The page text.
    """
    date = report["started_at"][:10]
    source = f"Model `{report['model']}`, judge `{report['judge_model']}`"
    host = f"host `{report['claude_version']}`"
    out = [
        "# Delete-the-rule survival report",
        "",
        f"{source}, {host}, first pass {date}, cost ${report['cost_usd']:.2f}.",
        "",
        "A gate may cite a level score as evidence that a cut is safe only for a `protected` rule.",
        "",
    ]
    for corpus in report["corpora"]:
        rules = [i for i in corpus["items"] if i["item"] != WHOLE_SKILL]
        count = Counter(i["status"] for i in rules)
        need, blank = corpus["cases_that_need_the_skill"], corpus["unscored_cases"]
        scored = len(corpus["baseline"]) - len(blank)
        gap = f"No baseline score for {len(blank)}: {', '.join(blank)}. " if blank else ""
        out += [
            f"## {corpus['skill']} ({corpus['split']} split)",
            "",
            f"{len(rules)} rules on {date}: "
            + ", ".join(f"{count[s]} {s}" for s in (PROTECTED, UNPROTECTED, UNKNOWN, NOT_RUN))
            + f". {len(need)} of {scored} scored cases need the skill. {gap}"
            f"Cost ${corpus['cost_usd']:.2f}.",
            "",
            "| Rule | Verdict | Mean drop | Cases | Reason |",
            "|---|---|---|---|---|",
            *(f"| `{i['item']}` | {_cells(i)} |" for i in corpus["items"]),
            "",
        ]
    return "\n".join(out).rstrip() + "\n"
