"""Decide which one-shot cases count, and report the rates (issue #8331). No I/O."""

from __future__ import annotations

import hashlib
from collections import Counter
from itertools import groupby
from operator import itemgetter
from typing import TYPE_CHECKING

from scripts.oneshot_cases import rules
from scripts.oneshot_cases.build import READY

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from scripts.oneshot_cases.rules import Record

#: The model whose cold failure admits a case. A new best model needs a new run.
ADMITTING_MODEL = "claude-fable-5-2"
SPLITS = ("heldout", "derive")
UNLABELED = "unlabeled"
SECOND_ATTEMPT = 2
SHARED = 3
#: The issue counts any failure. Only ``same-defect`` admits a case here.
FAILED = frozenset({rules.SAME_DEFECT, rules.OTHER_FAILURE, rules.UNRELATED})
COST_KEYS = ("cost_usd", "input_tokens", "output_tokens", "wall_seconds", "grade_seconds")


def rank(row: Record) -> str:
    """
    Returns:
        A fixed order that no result can move: the hash of the case id.
    """
    return hashlib.sha256(str(row["id"]).encode()).hexdigest()


def select_cases(
    corpus: Sequence[Record], split: str | None, per_pr: int, ids: Iterable[str] | None = None
) -> list[Record]:
    """``ids`` picks cases by name. Otherwise at most ``per_pr`` come from one pull
    request.

    Returns:
        Ready cases in rank order.
    """
    ready = [r for r in corpus if r["status"] == READY and split in {None, r["split"]}]
    ordered = sorted(ready, key=rank)
    if ids is not None:
        wanted = set(ids)
        return [row for row in ordered if row["id"] in wanted]
    seen: Counter[int] = Counter()
    places = []
    for row in ordered:
        seen[row["pr"]] += 1
        places += [seen[row["pr"]]]
    return [row for row, place in zip(ordered, places, strict=True) if place <= per_pr]


def grouped(pairs: Iterable[tuple[str, str]]) -> dict[str, list[str]]:
    """
    Returns:
        The second members under each first member, both in order.
    """
    groups = groupby(sorted(pairs), itemgetter(0))
    return {name: [value for _, value in same] for name, same in groups}


def one_per_case(rows: Iterable[Record], graders: Mapping[str, str]) -> dict[str, Record]:
    """
    Returns:
        The first attempt of each case. A run on another grader does not count.
    """
    out: dict[str, Record] = {}
    for row in rows:
        if row["attempt"] != 1 or graders.get(row["id"]) != row["grader"]:
            continue
        kept = out.get(row["id"])
        if kept is None or kept["verdict"] == rules.NO_RESULT:
            out[row["id"]] = row
    return out


def by_class(first: Mapping[str, Record], class_of: Mapping[str, str]) -> Record:
    """
    Returns:
        The rates of each defect class.
    """
    groups = grouped((class_of[case_id], row["verdict"]) for case_id, row in first.items())
    return {name: rules.rate_row(verdicts) for name, verdicts in groups.items()}


def run_cost(rows: Sequence[Record]) -> Record:
    """
    Returns:
        Totals and per-run means. ``unmeasured`` counts runs that reported no cost.
    """
    totals = {key: round(sum(float(row.get(key) or 0) for row in rows), 2) for key in COST_KEYS}
    count = len(rows)
    return {
        "runs": count,
        "unmeasured": sum(row.get("cost_usd") is None for row in rows),
        **totals,
        **{f"{key}_per_run": round(total / count, 2) for key, total in totals.items() if count},
    }


def model_summary(
    rows: Sequence[Record], corpus: Mapping[str, Record], class_of: Mapping[str, str]
) -> Record:
    first = one_per_case(rows, {case_id: row["grader"] for case_id, row in corpus.items()})
    splits = {
        split: rules.rate_row(r["verdict"] for i, r in first.items() if corpus[i]["split"] == split)
        for split in SPLITS
    }
    return {
        "by_split": {**splits, "all": rules.rate_row(r["verdict"] for r in first.values())},
        "by_class": by_class(first, class_of),
        "cost": run_cost(rows),
    }


def shared_line_only(ready: Mapping[str, Record], admitted: Iterable[str]) -> list[str]:
    """A first line such as ``assert 0 == 1`` says little about why a test failed.

    Returns:
        The admitted cases whose every hidden test fails with a line that the tests
        of ``SHARED`` or more pull requests also fail with.
    """
    pairs = {(digest, row["pr"]) for row in ready.values() for digest in row["hidden"].values()}
    spread = Counter(digest for digest, _ in pairs)
    return [
        case_id
        for case_id in admitted
        if all(spread[digest] >= SHARED for digest in ready[case_id]["hidden"].values())
    ]


def second_attempts(
    rows: Iterable[Record], admitted: set[str], graders: Mapping[str, str]
) -> Record:
    """A run writes the attempts of a case in order, so a second attempt belongs to
    the first attempt before it. It counts only when the report took that one.

    Returns:
        What pass counts alone buy a model on the cases that count.
    """
    rows = list(rows)
    first = one_per_case(rows, graders)
    before: dict[str, Record] = {}
    verdicts = []
    for row in rows:
        case_id = row["id"]
        if row["attempt"] == 1:
            before[case_id] = row
        elif case_id in admitted and case_id in first and before.pop(case_id, 0) is first[case_id]:
            verdicts.append(row["verdict"])
    return {**rules.rate_row(verdicts), "attempt": SECOND_ATTEMPT}


def summarize(
    corpus: Sequence[Record],
    runs: Mapping[str, Sequence[Record]],
    reviewer: Mapping[str, Record],
) -> Record:
    """
    Returns:
        The funnel, the rates per model, the cases that count, and the discards.
    """
    ready = {row["id"]: row for row in corpus if row["status"] == READY}
    class_of = {i: row.get("defect_class") or UNLABELED for i, row in ready.items()}
    kept = [row for rows in runs.values() for row in rows if row["id"] in ready]
    models = sorted({ADMITTING_MODEL, *(row["model"] for row in kept)})
    per_model = {name: [row for row in kept if row["model"] == name] for name in models}
    graders = {case_id: row["grader"] for case_id, row in ready.items()}
    first = one_per_case(per_model[ADMITTING_MODEL], graders)
    verdicts = grouped((row["verdict"], case_id) for case_id, row in first.items())
    failed = sum(len(ids) for name, ids in verdicts.items() if name in FAILED)
    admitted = verdicts.pop(rules.SAME_DEFECT, [])
    chosen = set(admitted)
    return {
        "admitting_model": ADMITTING_MODEL,
        "candidates": len(corpus),
        "screens": dict(sorted(Counter(row["status"] for row in corpus).items())),
        "ready_not_run": len(ready) - len(first),
        "admitted_count": len(admitted),
        "failed_in_any_way": failed,
        "admitted_on_a_shared_line": shared_line_only(ready, admitted),
        "admitted_by_split": dict(Counter(ready[i]["split"] for i in admitted)),
        "admitted_by_class": dict(sorted(Counter(class_of[i] for i in admitted).items())),
        "admitted_pull_requests": len({ready[i]["pr"] for i in admitted}),
        "discarded_by_model_run": {name: len(ids) for name, ids in verdicts.items()},
        "models": {
            name: {
                **model_summary(rows, ready, class_of),
                "on_admitted": rules.rate_row(
                    r["verdict"] for i, r in one_per_case(rows, graders).items() if i in chosen
                ),
                "second_attempt": second_attempts(rows, chosen, graders),
            }
            for name, rows in per_model.items()
        },
        "reviewer_catch_rate": dict(reviewer),
        "admitted": admitted,
        "discarded": verdicts,
    }


def percent(row: Record | None) -> str:
    if not row or not row["n"]:
        return "no data"
    low, high = row["ci95"]
    share = 100 * row["hits"] / row["n"]
    return f"{row['hits']}/{row['n']} ({share:.0f}%, CI {100 * low:.0f}% to {100 * high:.0f}%)"


def render_tables(summary: Record) -> str:
    """
    Returns:
        Markdown for the README and the pull request.
    """
    lines = []
    reviewer = summary["reviewer_catch_rate"]
    model = summary["models"].get(summary["admitting_model"])
    if model:
        lines += ["| Defect class | One-shot | Repeats the reviewed defect | Reviewer catch rate |"]
        lines += ["|---|---:|---:|---:|"]
        rows = [(name, row, reviewer.get(name)) for name, row in model["by_class"].items()]
        overall = reviewer.get("all")
        rows += [(f"**{name}**", model["by_split"][name], overall) for name in (*SPLITS, "all")]
        for name, row, seen in rows:
            cells = (name, percent(row["one_shot"]), percent(row["same_defect"]), percent(seen))
            lines.append(f"| {' | '.join(cells)} |")
    lines += ["", "| Dropped before any model ran | Candidates |", "|---|---:|"]
    lines += [f"| {k} | {n} |" for k, n in summary["screens"].items() if k != READY]
    return "\n".join(lines)
