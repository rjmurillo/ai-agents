"""Write what a recheck found: a table for people, and the comment on a failed merge."""

from __future__ import annotations

from collections import Counter
from typing import Any

from scripts.recheck.check import ERROR, FAIL, FIXED, NEEDS_PERSON, ORDER, PASS, UNCOVERED
from scripts.redact_secrets import redact_ci_sink

EVIDENCE_CHARS = 4000
VERDICTS = (*ORDER, UNCOVERED, ERROR)


def fenced(text: str) -> list[str]:
    """Return text as a code block that it cannot leave, without tokens."""
    safe = redact_ci_sink(text).text[:EVIDENCE_CHARS].replace("```", "'''")
    return ["```text", safe, "```"]


def open_questions(rows: list[dict[str, Any]]) -> list[str]:
    """Return the evidence of each result that a person must judge."""
    lines = []
    for row in rows:
        notes = [
            f"{check['id']}: {check['evidence']}"
            for check in row["checks"]
            if check["verdict"] in {FAIL, FIXED, NEEDS_PERSON}
        ]
        if row["verdict"] in {FAIL, FIXED, NEEDS_PERSON, ERROR}:
            text = "\n".join(filter(None, [row.get("note"), *notes]))
            lines += ["", f"**#{row['pr']}** {row['verdict']}", "", *fenced(text)]
    return ["", "### Needs a look", *lines] if lines else []


def summary(rows: list[dict[str, Any]]) -> str:
    """Return the pass rate, the cost, one table row per merge, and the open questions."""
    count = Counter(row["verdict"] for row in rows)
    judged = count[PASS] + count[FAIL] + count[FIXED]
    seconds = sum(row["seconds"] for row in rows)
    rate = f"{count[PASS]} of {judged} passed" if judged else "no merge got a verdict"
    lines = [
        "## Post-merge recheck",
        "",
        f"{rate}. Merges read: {len(rows)}. "
        + ", ".join(f"{name} {count[name]}" for name in VERDICTS)
        + ".",
        f"Cost: {seconds:.0f} s of machine time, {seconds / max(len(rows), 1):.0f} s per merge, "
        "0 model tokens.",
        "",
        "| PR | Verdict | Checks | Seconds |",
        "|---|---|---|---|",
    ]
    for row in rows:
        checks = ", ".join(f"{check['id']}: {check['verdict']}" for check in row["checks"])
        lines.append(f"| #{row['pr']} | {row['verdict']} | {checks or '-'} | {row['seconds']} |")
    return "\n".join(lines + open_questions(rows))


def marker_of(row: dict[str, Any]) -> str:
    """Return the hidden line that says which merge a comment reports."""
    return f"<!-- post-merge-recheck:{row['merge']} -->"


def evidence_comment(row: dict[str, Any]) -> str:
    """Return the comment that reports a failed recheck; its first line marks the merge."""
    lines = [
        marker_of(row),
        f"The post-merge recheck of #{row['pr']} (`{row['merge'][:12]}`) failed. The same steps "
        "passed on the commit before the merge, and they still fail on `main`.",
    ]
    for check in row["checks"]:
        if check["verdict"] == FAIL:
            text = f"{check['id']} ({check['condition']})\n\n{check['evidence']}"
            lines += ["", *fenced(text)]
    lines += [
        "",
        f"Definitions: `evals/post-merge-recheck/definitions.json` at "
        f"`{row['definitions_from'][:12]}`. "
        "To run it again, see Use in `evals/post-merge-recheck/README.md`.",
    ]
    return "\n".join(lines) + "\n"
