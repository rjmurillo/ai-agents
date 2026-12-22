"""Turn graded runs into one verdict. The rules live in `corpus.json` and are frozen with it."""

from __future__ import annotations

import math
import statistics
from fractions import Fraction
from typing import TYPE_CHECKING, NamedTuple

from .fd_cases import CONTROL, FINISH

if TYPE_CHECKING:
    from ..workflow_value.wv_types import Doc
    from .fd_cases import Case, Corpus

ARMS = ("plain", "toolkit")
NORMAL_95 = 1.96


class Row(NamedTuple):
    """The mean score of one case in each arm. Exact, so that a tie is a tie."""

    case: Case
    plain: Fraction
    toolkit: Fraction

    @property
    def gain(self) -> Fraction:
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


def interval(gains: list[float]) -> tuple[float, float] | None:
    """Return the normal 95% interval of the mean gain over the cases.

    It is there to read next to the verdict. The verdict rule does not use it.

    Returns:
        The low and the high end, or None for fewer than two cases.
    """
    try:
        mean, spread = statistics.fmean(gains), statistics.stdev(gains)
    except statistics.StatisticsError:
        return None
    reach = NORMAL_95 * spread / math.sqrt(len(gains))
    return mean - reach, mean + reach


def score(grade: Doc) -> Fraction:
    """Return the exact score of one run of a finish case.

    Returns:
        The share of hidden tests found, or 0 when the run broke something.
    """
    return Fraction(0 if grade["harmed"] else grade["found"], grade["hidden"])


def pair(cases: list[Case], records: list[Doc], reps: int) -> tuple[list[Row], list[str]]:
    """Pair the arms by case. A case with a missing run in either arm leaves both arms.

    Returns:
        The rows, and the ids of the cases left out.
    """
    scores = {
        (case.id, arm): [
            score(record["grade"])
            for record in records
            if (record["case"], record["arm"]) == (case.id, arm)
        ]
        for case in cases
        for arm in ARMS
    }
    whole = [case for case in cases if all(len(scores[case.id, arm]) == reps for arm in ARMS)]
    rows = [Row(case, *(statistics.mean(scores[case.id, arm]) for arm in ARMS)) for case in whole]
    return rows, [case.id for case in cases if case not in whole]


def decide(rule: Doc, rows: list[Row], dropped: int) -> tuple[str, str]:
    """Apply the frozen verdict rule to the finish cases.

    Returns:
        The verdict word and the reason in one sentence.
    """
    limit = {key: Fraction(str(value)) for key, value in rule.items()}
    total = len(rows) + dropped
    if not rows or dropped > limit["max_dropped_share"] * total:
        return "INCOMPLETE", f"{dropped} of {total} cases have a missing run."
    plain = statistics.mean(row.plain for row in rows)
    toolkit = statistics.mean(row.toolkit for row in rows)
    if min(plain, toolkit) > limit["too_easy_above"]:
        return (
            "TOO EASY",
            f"Both arms score above {rule['too_easy_above']:.0%}, so a gain could not show.",
        )
    if max(plain, toolkit) < limit["too_hard_below"]:
        return (
            "TOO HARD",
            f"Both arms score below {rule['too_hard_below']:.0%}, so a gain could not show.",
        )
    wins, losses = sum(row.gain > 0 for row in rows), sum(row.gain < 0 for row in rows)
    p, gain = sign_test(wins, losses), toolkit - plain
    facts = (
        f"The toolkit is ahead in {wins} and behind in {losses} of {len(rows)} cases "
        f"(p = {p:.3f}), a mean gain of {float(gain):+.1%}."
    )
    if p < limit["alpha"] and abs(gain) >= limit["min_gain"]:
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
    gains = [float(row.gain) for row in rows]
    return {
        "verdict": word,
        "reason": reason,
        "mean_plain": statistics.fmean(row.plain for row in rows) if rows else None,
        "mean_toolkit": statistics.fmean(row.toolkit for row in rows) if rows else None,
        "gain_interval_95": interval(gains),
        "dropped": dropped,
        "arms": {arm: _arm_facts(records, arm, kinds) for arm in ARMS},
        "cases": [
            {
                "id": r.case.id,
                "group": r.case.group,
                "plain": float(r.plain),
                "toolkit": float(r.toolkit),
            }
            for r in rows
        ],
    }


FORGE_NOTE = (
    "A patch can forge its own grade, because the hidden tests run the code of the agent. "
    "Read the `patch.diff` of the runs that passed before you trust this verdict."
)


def _cell(value: float | None, style: str = ".0%") -> str:
    if value is None:
        return "n/a"
    return format(value, style)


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
    made_with = (
        f"Model `{plan['model']}`, effort `{plan['effort']}`, {plan['reps']} runs per arm and case, "
        f"toolkit from {plan['toolkit_ref'] or 'the base commit of each case'}. "
        f"Corpus `{plan['cases_sha256'][:12]}`."
    )
    lines = [
        "# Finish the draft: report", "",
        f"Verdict: **{report['verdict']}**. {report['reason']}", "",
        FORGE_NOTE, "",
        f"95% interval of the mean gain: {_cell(low, '+.1%')} to {_cell(high, '+.1%')}.", "",
        made_with, "",
        "| Measure | Plain | Toolkit |", "|---|---|---|",
        *(f"| {name} | {left} | {right} |" for name, left, right in table), "",
        "| Case | Group | Plain | Toolkit |", "|---|---|---|---|",
        *(f"| {r['id']} | {r['group']} | {r['plain']:.0%} | {r['toolkit']:.0%} |" for r in report["cases"]),
    ]  # fmt: skip
    if report["dropped"]:
        lines += ["", f"Left out, a run is missing: {', '.join(report['dropped'])}."]
    return "\n".join(lines) + "\n"
