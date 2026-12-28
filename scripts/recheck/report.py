"""Write what a recheck found: a table for people, and the comment on a failed merge."""

from __future__ import annotations

from collections import Counter
from typing import Any

from scripts.recheck.check import BROKEN_BEFORE, FAIL, PASS, PENDING, UNCOVERED
from scripts.redact_secrets import redact_ci_sink

EVIDENCE_CHARS = 4000
VERDICTS = (PASS, FAIL, BROKEN_BEFORE, PENDING, UNCOVERED)


def summary(rows: list[dict[str, Any]]) -> str:
    """Return the pass rate, the cost, and one table row per merge."""
    count = Counter(row["verdict"] for row in rows)
    judged = count[PASS] + count[FAIL]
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
    return "\n".join(lines)


def evidence_comment(row: dict[str, Any]) -> str:
    """Return the comment that reports a failed recheck; its first line marks the merge."""
    lines = [
        f"<!-- post-merge-recheck:{row['merge']} -->",
        f"The post-merge recheck of #{row['pr']} (`{row['merge'][:12]}`) failed. "
        "The same check passed on the commit before the merge.",
    ]
    for check in row["checks"]:
        if check["verdict"] == FAIL:
            evidence = redact_ci_sink(check["evidence"]).text[:EVIDENCE_CHARS].replace("```", "'''")
            lines += ["", f"**{check['id']}** ({check['condition']}):", "", "```text", evidence]
            lines.append("```")
    lines += [
        "",
        f"Definitions: `evals/post-merge-recheck/definitions.json` at "
        f"`{row['definitions_from'][:12]}`. "
        f"Run it again: `python scripts/ci/post_merge_recheck.py --pr {row['pr']} --out r.jsonl`.",
    ]
    return "\n".join(lines) + "\n"
