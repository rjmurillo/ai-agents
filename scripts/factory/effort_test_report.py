"""Compare the two arms of the worker effort test.

A lane counts for the arm that it was assigned, also when its effort changed later. That
keeps the comparison fair: a lane that medium effort could not finish stays a medium lane.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.effort_test_arms import arm
from scripts.factory.model_frontier_pairs import MIN_DECIDED, MIN_DELIVERIES
from scripts.factory.model_frontier_report import table
from scripts.factory.model_frontier_switch import Switch, percent

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.effort_test_arms import Arm, Spend
    from scripts.factory.effort_test_config import EffortTest
    from scripts.factory.effort_test_lanes import Lane
    from scripts.factory.loop_core import JsonObject

USAGE_QUERY = """
SELECT session_id, model, count() AS requests, sum(input_tokens) AS input,
       sum(output_tokens) AS output, sum(cache_read_tokens) AS cache_read,
       sum(cache_write_tokens) AS cache_write
FROM (
  SELECT * FROM hub.requests_meta
  WHERE session_id IN {sessions:Array(String)} AND account != ''
    AND ts >= {since:DateTime64(3, 'UTC')}
  LIMIT 1 BY file
)
GROUP BY session_id, model ORDER BY session_id, model LIMIT 5000
"""
QUERY_LIMIT = 5000
TOKENS = ("input", "output", "cache_read", "cache_write")


class Sorted(NamedTuple):
    """The lanes since the test started, by what the report does with them."""

    arms: dict[str, list[Lane]]
    excluded: dict[str, int]
    invalid: int
    skipped: list[Lane]
    failed: int
    misplaced: int
    handoffs: list[Lane]

    @property
    def unmarked(self) -> int:
        """Count the threads without a test line."""
        return len(self.skipped)


def sort_lanes(lanes: Iterable[Lane], test: EffortTest) -> Sorted:
    """Put each lane since the test started into an arm or a reason to leave it out.

    An earlier lane with a line of this test also shows that the test started.

    Returns:
        The sorted lanes. ``invalid`` counts a line whose arm is not the one of its key,
        ``failed`` a brief that says that the assignment failed, and ``misplaced`` a brief that
        holds a line, but not as its whole last line. ``skipped`` holds the threads without a
        line, and ``handoffs`` the standing threads that launch workers.
    """
    arms: dict[str, list[Lane]] = {effort: [] for effort in test.arms}
    excluded: Counter[str] = Counter()
    skipped: list[Lane] = []
    handoffs: list[Lane] = []
    invalid = failed = misplaced = 0
    started = False
    for lane in lanes:
        mark = lane.mark if lane.mark and lane.mark.test == test.id else None
        started = started or mark is not None or lane.created_at >= test.started_at
        if lane.failed:
            failed += 1
        elif lane.handoff:  # Before ``misplaced``: a handoff can quote a test line.
            handoffs.append(lane)
        elif lane.misplaced:
            misplaced += 1
        elif mark is None:
            if started:
                skipped.append(lane)
        elif mark.excluded:
            excluded[mark.excluded] += 1
        elif mark.arm != test.arm_for(mark.key):
            invalid += 1
        else:
            arms[mark.arm].append(lane)
    return Sorted(arms, excluded, invalid, skipped, failed, misplaced, handoffs)


def usage_call(found: Sorted) -> JsonObject | None:
    """Prepare the hub query for the spend of both arms.

    Returns:
        The arguments of the gateway's ``run_query`` tool, or None without a session.
    """
    lanes = [lane for group in found.arms.values() for lane in group if lane.sessions]
    if not lanes:
        return None
    since = min(lane.created_at for lane in lanes).replace("T", " ").removesuffix("Z")
    sessions = sorted({session for lane in lanes for session in lane.sessions})
    return {"query": USAGE_QUERY, "params": {"sessions": list(sessions), "since": since}}


def read_usage(text: str, test: EffortTest) -> dict[str, tuple[float, float]]:
    """Price the answer of the hub query.

    Returns:
        The low and the high spend in USD per session.

    Raises:
        TypeError: When the file is not an answer.
        ValueError: When the query limit cut the answer, or when a model has no list price.
    """
    answer = json.loads(text)
    if isinstance(answer, dict) and isinstance(answer.get("result"), str):
        answer = json.loads(answer["result"])
    if not (isinstance(answer, dict) and "columns" in answer):
        message = "the usage file does not hold the answer of the hub query"
        raise TypeError(message)
    columns = cast("list[str]", answer["columns"])
    rows = [dict(zip(columns, row, strict=True)) for row in cast("list[list[str]]", answer["rows"])]
    if len(rows) >= QUERY_LIMIT:
        message = f"the hub answer has {len(rows)} rows, so the query limit cut it"
        raise ValueError(message)
    spend: dict[str, tuple[float, float]] = {}
    for row in rows:
        low, high = spend.get(row["session_id"], (0.0, 0.0))
        extra = test.price(row["model"], {name: float(row[name]) for name in TOKENS})
        spend[row["session_id"]] = (low + extra[0], high + extra[1])
    return spend


def must_stop(treatment: Arm, test: EffortTest) -> bool:
    """Apply the stop rule to the treatment arm.

    Returns:
        True when it has enough decided PRs and a merge rate under the floor.
    """
    decided = treatment.decided
    return decided >= test.stop_after and treatment.merged < test.min_success_rate * decided


def verdict(control: Arm, treatment: Arm, test: EffortTest) -> str:
    """Say what to do with the test now.

    Returns:
        One sentence. It never names a winner: a person compares the numbers.
    """
    if not test.active:
        return "STOPPED: new workers take their class pick. The numbers are for the ruling."
    if must_stop(treatment, test):
        return (
            f"STOP: {treatment.effort} merged {treatment.merged} of {treatment.decided} decided "
            f"PRs, under the {test.min_success_rate:.0%} floor. {control.effort} merged "
            f"{control.merged} of {control.decided}. `assign` gives new workers the default pick. "
            f"This is not proof. Compare {treatment.effort} with {control.effort} before you set "
            "`status: stopped` in worker-effort-test.yaml. WORKER-EFFORT-TEST.md has the next step."
        )
    if control.large and treatment.large:
        return "READY: both arms have a large sample. Compare them and ask June for a ruling."
    needs = [
        f"{a.effort} has {a.decided} of {MIN_DECIDED} decided PRs "
        f"and {a.delivered} of {MIN_DELIVERIES} deliveries"
        for a in (control, treatment)
        if not a.large
    ]
    return f"COLLECTING: {'; '.join(needs)}."


def switch_line(control: Arm, treatment: Arm) -> str:
    """Apply June's rule for a switch to medium. FRONTIER.md says how this code reads the rule.

    Returns:
        One Markdown paragraph. ``assign`` does not print it, because it has no spend.
    """
    switch = Switch(control.level, treatment.level)
    numbers = []
    if (drop := switch.rate_drop) is not None:
        verb = "rises" if drop < 0 else "drops"
        numbers.append(f"the accepted rate {verb} by {percent(abs(drop))} points")
    if switch.saving is not None:
        numbers.append(f"the saving is at least {percent(switch.saving)}%")
    answer = f"is not shown to hold: {'; '.join(switch.missing)}" if switch.missing else "holds"
    measured = f" Measured: {', '.join(numbers)}." if numbers else ""
    return f"**June's switch rule** {answer}.{measured} This report changes no route."


def _usd(spend: Spend, merged: int = 1) -> str:
    if not (spend.high and merged):
        return "unknown"
    return f"{spend.low / merged:,.2f} to {spend.high / merged:,.2f}"


def render(found: Sorted, test: EffortTest, usage: dict[str, tuple[float, float]]) -> str:
    """Write the report. It holds counts only: no thread ID, session ID or title.

    Returns:
        The report as Markdown.
    """
    control, treatment = (arm(e, found.arms[e], test.model, usage) for e in test.arms)
    rows = [
        (
            a.effort, a.lanes, a.off_route, a.changed, a.runs, a.delivered,
            f"{a.merged} of {a.decided}", a.rescued, a.open, _usd(a.spend), a.spend.missing,
            _usd(a.spend, a.merged),
        )
        for a in (control, treatment)
    ]  # fmt: skip
    head = (
        "Arm | Lanes | Started off route | Route changed | T3 runs | Deliveries | "
        "Merged of decided PRs | Rescued | Open | Spend, USD | Sessions without spend | "
        "USD per merged PR"
    )
    reasons = ", ".join(f"{name} {count}" for name, count in sorted(found.excluded.items()))
    left_out = (
        f"Left out: {reasons or 'none excluded'}; {found.unmarked} other agent threads without "
        f"a test line (the test started at {test.started_at}), reviewers too; "
        f"{found.invalid} with a line that does not match its key; "
        f"{found.misplaced} with a line that is not the whole last line of the brief; "
        f"{found.failed} where the assignment failed; {len(found.handoffs)} that launch "
        "workers (standing threads, not launches). The spend leaves out each takeover, so an "
        "arm with more failures looks too cheap. A lane that never opens a PR is in neither the "
        "accepted rate nor the saving."
    )
    parts = [verdict(control, treatment, test), switch_line(control, treatment)]
    return "\n\n".join([*parts, table(head, rows), left_out])
