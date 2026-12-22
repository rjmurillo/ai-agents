"""Turn graded runs into one verdict. The rules live in the case file and are frozen with it."""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple

from .fd_cases import CONTROL, FINISH

if TYPE_CHECKING:
    from ..workflow_value.wv_types import Doc
    from .fd_cases import Case, Corpus

ARMS = ("plain", "toolkit")
RESAMPLES = 10_000
SEED = 20261222


class Row(NamedTuple):
    """The mean score of one case in each arm."""

    case: Case
    plain: float
    toolkit: float

    @property
    def gain(self) -> float:
        """Return how much the toolkit adds on this case.

        Returns:
            The toolkit score less the plain score.
        """
        return self.toolkit - self.plain


def sign_test(wins: int, losses: int) -> float:
    """Return the exact two-sided sign test over the cases where the arms differ.

    Returns:
        The p value, 1.0 when no case differs.
    """
    n = wins + losses
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / math.pow(2, n))


def interval(gains: list[float]) -> tuple[float, float]:
    """Return the 95% bootstrap interval of the mean gain, resampling whole cases.

    Returns:
        The low and the high end.
    """
    draw = random.Random(SEED)
    means = sorted(statistics.fmean(draw.choices(gains, k=len(gains))) for _ in range(RESAMPLES))
    return means[int(0.025 * RESAMPLES)], means[int(0.975 * RESAMPLES) - 1]


def pair(cases: list[Case], records: list[Doc], reps: int) -> tuple[list[Row], list[str]]:
    """Pair the arms by case. A case with a missing run in either arm leaves both arms.

    Returns:
        The rows, and the ids of the cases left out.
    """
    scores: dict[tuple[str, str], list[float]] = defaultdict(list)
    for record in records:
        scores[record["case"], record["arm"]].append(record["grade"]["score"])
    rows, dropped = [], []
    for case in cases:
        got = [scores[case.id, arm] for arm in ARMS]
        if all(len(values) == reps for values in got):
            rows.append(Row(case, *(statistics.fmean(values) for values in got)))
        else:
            dropped.append(case.id)
    return rows, dropped


def decide(rule: Doc, rows: list[Row], dropped: int) -> tuple[str, str]:
    """Apply the frozen verdict rule to the finish cases.

    Returns:
        The verdict word and the reason in one sentence.
    """
    total = len(rows) + dropped
    if not rows or dropped > rule["max_dropped_share"] * total:
        return "INCOMPLETE", f"{dropped} of {total} cases have a missing run."
    plain = statistics.fmean(row.plain for row in rows)
    toolkit = statistics.fmean(row.toolkit for row in rows)
    if min(plain, toolkit) > rule["too_easy_above"]:
        return (
            "TOO EASY",
            f"Both arms score above {rule['too_easy_above']:.0%}, so a gain could not show.",
        )
    if max(plain, toolkit) < rule["too_hard_below"]:
        return (
            "TOO HARD",
            f"Both arms score below {rule['too_hard_below']:.0%}, so a gain could not show.",
        )
    wins, losses = sum(row.gain > 0 for row in rows), sum(row.gain < 0 for row in rows)
    p, gain = sign_test(wins, losses), toolkit - plain
    facts = (
        f"The toolkit is ahead in {wins} and behind in {losses} of {len(rows)} cases "
        f"(p = {p:.3f}), a mean gain of {gain:+.1%}."
    )
    if p < rule["alpha"] and abs(gain) >= rule["min_gain"]:
        return ("TOOLKIT HELPS" if gain > 0 else "TOOLKIT HURTS"), facts
    return "NO DIFFERENCE SHOWN", facts


def _share(
    records: list[Doc], arm: str, kinds: dict[str, str], kind: str, key: str
) -> float | None:
    values = [
        bool(record["grade"][key])
        for record in records
        if record["arm"] == arm and kinds[record["case"]] == kind
    ]
    return statistics.fmean(values) if values else None


def _arm_facts(records: list[Doc], arm: str, kinds: dict[str, str]) -> Doc:
    mine = [record for record in records if record["arm"] == arm]
    churn = [record["changed_lines"] for record in mine if kinds[record["case"]] == CONTROL]
    return {
        "runs": len(mine),
        "one_shot_rate": _share(records, arm, kinds, FINISH, "one_shot"),
        "broke_something_rate": _share(records, arm, kinds, FINISH, "harmed"),
        "control_broken_rate": _share(records, arm, kinds, CONTROL, "harmed"),
        "control_median_changed_lines": statistics.median(churn) if churn else None,
        "cost_usd": sum(record["cost_usd"] or 0 for record in mine),
        "median_seconds": statistics.median(r["seconds"] for r in mine) if mine else None,
        "stopped_early": sum(record["stopped_by"] is not None for record in mine),
        "runs_with_a_skill": sum(bool(record["skills_used"]) for record in mine),
    }


def summarize(corpus: Corpus, cases: list[Case], records: list[Doc], reps: int) -> Doc:
    """Build the report data from graded records.

    Returns:
        The verdict, the facts of each arm, and one row for each case.
    """
    finish = [case for case in cases if case.kind == FINISH]
    kinds = {case.id: case.kind for case in cases}
    rows, dropped = pair(finish, records, reps)
    word, reason = decide(corpus.verdict, rows, len(dropped))
    gains = [row.gain for row in rows]
    return {
        "verdict": word,
        "reason": reason,
        "mean_plain": statistics.fmean(row.plain for row in rows) if rows else None,
        "mean_toolkit": statistics.fmean(row.toolkit for row in rows) if rows else None,
        "gain_interval_95": interval(gains) if rows else None,
        "dropped": dropped,
        "arms": {arm: _arm_facts(records, arm, kinds) for arm in ARMS},
        "cases": [
            {"id": r.case.id, "group": r.case.group, "plain": r.plain, "toolkit": r.toolkit}
            for r in rows
        ],
    }


def _cell(value: float | None, style: str = ".0%") -> str:
    return "n/a" if value is None else format(value, style)


def markdown(report: Doc, plan: Doc) -> str:
    """Write the report for a reader.

    Returns:
        The Markdown text.
    """
    plain, toolkit = report["arms"]["plain"], report["arms"]["toolkit"]
    low, high = report["gain_interval_95"] or (None, None)
    table = [
        ("Mean score, finish cases", _cell(report["mean_plain"]), _cell(report["mean_toolkit"])),
        (
            "Ready to merge in one try",
            _cell(plain["one_shot_rate"]),
            _cell(toolkit["one_shot_rate"]),
        ),
        (
            "Broke a passing test",
            _cell(plain["broke_something_rate"]),
            _cell(toolkit["broke_something_rate"]),
        ),
        (
            "Controls broken",
            _cell(plain["control_broken_rate"]),
            _cell(toolkit["control_broken_rate"]),
        ),
        (
            "Controls, median lines changed",
            _cell(plain["control_median_changed_lines"], ".0f"),
            _cell(toolkit["control_median_changed_lines"], ".0f"),
        ),
        (
            "Runs that started a skill",
            str(plain["runs_with_a_skill"]),
            str(toolkit["runs_with_a_skill"]),
        ),
        ("Runs stopped by a cap", str(plain["stopped_early"]), str(toolkit["stopped_early"])),
        (
            "Cost of runs that report one, list price",
            _cell(plain["cost_usd"], ".2f"),
            _cell(toolkit["cost_usd"], ".2f"),
        ),
    ]
    lines = [
        "# Finish the draft: report", "",
        f"Verdict: **{report['verdict']}**. {report['reason']}", "",
        f"95% interval of the mean gain: {_cell(low, '+.1%')} to {_cell(high, '+.1%')}.", "",
        f"Model `{plan['model']}`, effort `{plan['effort']}`, {plan['reps']} runs per arm and case, "
        f"toolkit from {plan['toolkit_ref'] or 'the base commit of each case'}. "
        f"Case file `{plan['cases_sha256'][:12]}`.", "",
        "| Measure | Plain | Toolkit |", "|---|---|---|",
        *(f"| {name} | {left} | {right} |" for name, left, right in table), "",
        "| Case | Group | Plain | Toolkit |", "|---|---|---|---|",
        *(f"| {r['id']} | {r['group']} | {r['plain']:.0%} | {r['toolkit']:.0%} |" for r in report["cases"]),
    ]  # fmt: skip
    if report["dropped"]:
        lines += ["", f"Left out, a run is missing: {', '.join(report['dropped'])}."]
    return "\n".join(lines) + "\n"
