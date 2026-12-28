"""The cycle ledger: one GitHub issue whose comments record each judge cycle.

Each comment holds one JSON record. The records drive the two loop rules:

- Cadence: two consecutive cycles without new friction lower the cadence by the
  configured factor, up to the configured maximum. A cycle with new friction
  restores the initial cadence. New friction is a new issue, or an open pattern
  issue that failed again: its count needs more sessions, so the judge keeps on.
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
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import (
        CadenceConfig,
        CommentRow,
        Config,
        CycleRecord,
        Decision,
    )

CYCLE_MARKER = "<!-- friction-judge-cycle -->"
_JSON_BLOCK = re.compile(r"```json\n(.*?)\n```", re.DOTALL)
THREAD_SOURCES = frozenset({"transcripts", "hub"})
RUN_SOURCES = frozenset({"actions", "hub"})


def render_record(record: CycleRecord) -> str:
    decision = record["decision"]
    summary = (
        f"Cycle {record['cycle_id']}: {len(record['new_filed'])} new, "
        f"{len(record['duplicates'])} already filed, decision `{decision['action']}`, "
        f"cadence {decision['cadence_minutes']} minutes."
    )
    payload = json.dumps(record, indent=2, sort_keys=True)
    return f"{CYCLE_MARKER}\n{summary}\n\n```json\n{payload}\n```\n"


def _decode_block(body: str) -> list[CycleRecord]:
    match = _JSON_BLOCK.search(body)
    if match is None:
        return []
    try:
        record: CycleRecord = json.loads(match.group(1))
    except json.JSONDecodeError:
        return []
    return [record]


def parse_records(comments: list[CommentRow], author: str) -> list[CycleRecord]:
    """Cycle records in comment order, from ``author`` only.

    A comment from anyone else, or without the marker, is ignored: a forged
    record could otherwise stop the judge or change its cadence.

    Returns:
        The decoded records. A comment with a malformed JSON block adds none.
    """
    records: list[CycleRecord] = []
    for comment in comments:
        body = comment.get("body") or ""
        if author and comment.get("author") == author and CYCLE_MARKER in body:
            records += _decode_block(body)
    return records


def source_up(state: str) -> bool:
    """Whether a source state says the source was read: ``ok`` or ``ok (<note>)``.

    Returns:
        True for a read source, False for an unavailable one.
    """
    return state == "ok" or state.startswith("ok (")


def _found_new(record: CycleRecord) -> bool:
    return bool(record.get("new_filed") or record.get("recurred"))


def decide(history: list[CycleRecord], current: CycleRecord, cadence: CadenceConfig) -> Decision:
    """Apply the abort and cadence rules to the finished cycle ``current``.

    Returns:
        The decision: ``abort``, ``reset_cadence``, ``lower_cadence``, or ``continue``.
    """
    minutes = int(current["cadence_minutes"])
    down = {name for name, state in current["sources"].items() if not source_up(state)}
    for kind, needed in (("thread", THREAD_SOURCES), ("run", RUN_SOURCES)):
        if needed <= down:
            routes = ", ".join(f"{n}: {current['sources'][n]}" for n in sorted(needed))
            return {
                "action": "abort",
                "cadence_minutes": minutes,
                "reason": f"no route to {kind} records ({routes})",
            }
    prior = history[-1] if history else None
    baseline = "no_prior_cycle"
    if prior is not None:
        prior_tokens = int(prior.get("friction_tokens") or 0)
        scan_tokens = current["scan_tokens"]
        if prior_tokens <= 0:
            baseline = "not_comparable"
        elif scan_tokens is None:
            baseline = "scan_cost_unmeasured"
        elif scan_tokens > prior_tokens:
            return {
                "action": "abort",
                "cadence_minutes": minutes,
                "token_check": "scan_over_friction",
                "reason": (
                    f"scan cost {scan_tokens} tokens, over the {prior_tokens} "
                    "tokens of friction the prior cycle found"
                ),
            }
        else:
            baseline = "scan_under_friction"
    initial = int(cadence["initial_minutes"])
    if _found_new(current) and minutes != initial:
        return {
            "action": "reset_cadence",
            "cadence_minutes": initial,
            "token_check": baseline,
            "reason": "this cycle found new friction, so the cadence returns to its initial value",
        }
    if prior is not None and not _found_new(current) and not _found_new(prior):
        lowered = min(int(cadence["max_minutes"]), int(minutes * float(cadence["backoff_factor"])))
        if lowered > minutes:
            return {
                "action": "lower_cadence",
                "cadence_minutes": lowered,
                "token_check": baseline,
                "reason": "two consecutive cycles found no new friction",
            }
    return {
        "action": "continue",
        "cadence_minutes": minutes,
        "token_check": baseline,
        "reason": "no rule fired",
    }


def find_ledger(gh: GitHub, config: Config) -> tuple[int, str] | None:
    """The open ledger issue and its author. Only a maintainer can apply its label.

    Returns:
        The issue number and author, or None when no ledger issue exists.
    """
    title = config["ledger"]["title"]
    matches = [i for i in gh.list_issues(label=config["ledger"]["label"]) if i["title"] == title]
    return (int(matches[0]["number"]), str(matches[0].get("author") or "")) if matches else None


def ledger_history(gh: GitHub, found: tuple[int, str] | None) -> list[CycleRecord]:
    """Cycle records written by the ledger author; comments from anyone else are ignored.

    Returns:
        The records in comment order, or an empty list when there is no ledger.
    """
    if found is None:
        return []
    number, author = found
    return parse_records(gh.issue_comments(number), author)


def closed_ledger_history(gh: GitHub, config: Config, start: str) -> list[CycleRecord]:
    """The records of each ledger that closed at or after ``start``.

    A closed ledger is trusted on the same terms as the open one: only a maintainer can
    apply its label, and only its author's comments count.

    Returns:
        The records, ledger by ledger.
    """
    title, label = config["ledger"]["title"], config["ledger"]["label"]
    return [
        record
        for issue in gh.list_issues(label=label, state="closed")
        if issue["title"] == title and (issue.get("closedAt") or "") >= start
        for record in ledger_history(gh, (int(issue["number"]), str(issue.get("author") or "")))
    ]


class TrustedAuthors:
    """The accounts whose friction issues the judge treats as its own.

    They are the author of the open ledger, the repository owner, and the author of a
    closed ledger.
    """

    def __init__(self, gh: GitHub, config: Config, found: tuple[int, str] | None) -> None:
        self.gh = gh
        self.ledger = config["ledger"]
        self.known = {found[1]: True} if found else {}
        self.known |= {config["repo"]["owner"]: True, "": False}

    def __contains__(self, author: object) -> bool:
        if not isinstance(author, str):
            return False
        if author not in self.known:
            title, label = self.ledger["title"], self.ledger["label"]
            closed = self.gh.list_issues(
                search=f'author:{author} "{title}" in:title label:"{label}"', state="closed"
            )
            self.known[author] = any(
                i["title"] == title and i.get("author") == author for i in closed
            )
        return self.known[author]
