"""The cycle ledger: one GitHub issue whose comments record each judge cycle.

Each comment holds one JSON record. The records drive the two loop rules:

- Cadence: two consecutive cycles that file no new issue lower the cadence by
  the configured factor, up to the configured maximum. A cycle that files a new
  issue restores the initial cadence.
- Abort: a cycle aborts when it cannot read thread records (transcripts and the
  hub both down) or run records (Actions and the hub both down), or when its
  scan cost more tokens than the token-measured friction of the prior cycle.

Friction "found" in a cycle means every finding the cycle observed, new or
already filed: friction that recurs is still friction. When the prior cycle
measured no friction in tokens, the token comparison has no baseline, so the
cadence rule governs instead and the record says ``not_comparable``.
"""

from __future__ import annotations

import json
import re
from typing import Any

CYCLE_MARKER = "<!-- friction-judge-cycle -->"
_JSON_BLOCK = re.compile(r"```json\n(.*?)\n```", re.DOTALL)
THREAD_SOURCES = frozenset({"transcripts", "hub"})
RUN_SOURCES = frozenset({"actions", "hub"})


def render_record(record: dict[str, Any]) -> str:
    summary = (
        f"Cycle {record['cycle_id']}: {len(record['new_filed'])} new, "
        f"{len(record['duplicates'])} already filed, decision `{record['decision']['action']}`, "
        f"cadence {record['decision']['cadence_minutes']} minutes."
    )
    payload = json.dumps(record, indent=2, sort_keys=True)
    return f"{CYCLE_MARKER}\n{summary}\n\n```json\n{payload}\n```\n"


def parse_records(comments: list[dict[str, Any]], author: str) -> list[dict[str, Any]]:
    """Cycle records in comment order, from ``author`` only.

    A comment from anyone else, or without the marker, is ignored: a forged
    record could otherwise stop the judge or change its cadence.
    """
    records = []
    for comment in comments:
        body = str(comment.get("body") or "")
        if not author or comment.get("author") != author or CYCLE_MARKER not in body:
            continue
        match = _JSON_BLOCK.search(body)
        if match:
            try:
                records.append(json.loads(match.group(1)))
            except json.JSONDecodeError:
                continue
    return records


def decide(
    history: list[dict[str, Any]], current: dict[str, Any], cadence: dict[str, Any]
) -> dict[str, Any]:
    """Apply the abort and cadence rules to the finished cycle ``current``."""
    minutes = int(current["cadence_minutes"])
    down = {name for name, state in current["sources"].items() if state != "ok"}
    for kind, needed in (("thread", THREAD_SOURCES), ("run", RUN_SOURCES)):
        if needed <= down:
            routes = ", ".join(f"{n}: {current['sources'][n]}" for n in sorted(needed))
            return {
                "action": "abort",
                "cadence_minutes": minutes,
                "reason": f"no route to {kind} records ({routes})",
            }
    prior = history[-1] if history else None
    token_check = "no_prior_cycle"
    if prior is not None:
        prior_tokens = int(prior.get("friction_tokens") or 0)
        if prior_tokens <= 0:
            token_check = "not_comparable"
        elif int(current["scan_tokens"]) > prior_tokens:
            return {
                "action": "abort",
                "cadence_minutes": minutes,
                "token_check": "scan_over_friction",
                "reason": (
                    f"scan cost {current['scan_tokens']} tokens, over the {prior_tokens} "
                    "tokens of friction the prior cycle found"
                ),
            }
        else:
            token_check = "scan_under_friction"
    initial = int(cadence["initial_minutes"])
    if current["new_filed"] and minutes != initial:
        return {
            "action": "reset_cadence",
            "cadence_minutes": initial,
            "token_check": token_check,
            "reason": "this cycle filed new friction, so the cadence returns to its initial value",
        }
    if prior is not None and not current["new_filed"] and not prior.get("new_filed"):
        lowered = min(int(cadence["max_minutes"]), int(minutes * float(cadence["backoff_factor"])))
        if lowered > minutes:
            return {
                "action": "lower_cadence",
                "cadence_minutes": lowered,
                "token_check": token_check,
                "reason": "two consecutive cycles filed no new friction",
            }
    return {
        "action": "continue",
        "cadence_minutes": minutes,
        "token_check": token_check,
        "reason": "no rule fired",
    }
