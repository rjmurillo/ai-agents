"""Compare the arms of an experiment by what each accepted result cost.

A result is one real issue with all its tests green, so a queue run can give several.
Every run counts. A run that did not complete is not accepted, and its spend stays in
the sum. A value that nobody measured is never 0. The report names no winner.
"""

from __future__ import annotations

from collections import Counter
from itertools import pairwise
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.cradle.fidelity import FRESH_FIELDS, refuse_repeats
from scripts.cradle.grade import Grade
from scripts.cradle.record import HTTP_OK
from scripts.cradle.sandbox import CradleError
from scripts.oneshot_cases.sandbox import SandboxError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from scripts.cradle.record import Record

#: Issue #8209 asks for this many runs of each arm.
MIN_RUNS = 3
MIN_ARMS = 2
OUTCOMES = {True: "accepted", False: "rejected", None: "not graded"}
NOT_COMPLETED = "not completed"
#: Two arms must be equal in these, or the settings are not the only difference.
FIXED = ("model", "effort", "harness", "transport")
CONTEXT_FIELDS = ("input_tokens", "cache_read_tokens", "cache_write_tokens")
#: A record does not hold the limits that these two statuses speak of.
LIMITED = ("budget_exhausted", "timed_out")
#: No reply came back: the run ended first, or a gateway lost a call that it had sent.
#: The proxy writes 502 for a lost call too, and the provider can bill each of these.
NO_REPLY = frozenset({None, 502, 504})
DIGITS = 6


class Spend(NamedTuple):
    """One metric of one run: the value, or None, and the part that is known."""

    value: float | None
    known: float


class Graded(NamedTuple):
    """A record with its grade."""

    record: Record
    grade: Grade


class Run(TypedDict):
    """One run in the report."""

    run_id: str
    scenario: str
    attempt: int
    status: str
    outcome: str
    reason: str
    #: Each real issue of a completed run that has a grade.
    issues: dict[str, bool]
    spend: dict[str, float | None]
    requests: int
    peak_context_tokens: int | None
    tokens_before_compactions: list[int | None]


class Cost(TypedDict):
    """One metric over a group. ``total`` is null when a run did not measure it."""

    total: float | None
    per_accepted: float | None
    #: What the runs did measure. The true total is not lower.
    at_least: float
    runs_not_measured: int


class Totals(TypedDict):
    """A group of runs. ``accepted`` counts issues and not runs."""

    runs: int
    accepted: int
    spend: dict[str, Cost]


class Arm(TypedDict):
    """One arm: all its runs together, each scenario alone, and each run."""

    settings: dict[str, str]
    total: Totals
    scenarios: dict[str, Totals]
    runs: list[Run]


class Report(TypedDict):
    """The comparison. ``incomplete`` says what it lacks, ``notes`` what to look at."""

    complete: bool
    incomplete: list[str]
    notes: list[str]
    arms: dict[str, Arm]


def _refuse_mix(values: Iterable[str], what: str) -> None:
    if len(set(values)) > 1:
        message = f"the records cannot be compared: they differ in {what}"
        raise CradleError(message)


def _by_scenario(records: Sequence[Record]) -> dict[str, list[Record]]:
    names = sorted({record["scenario_id"] for record in records})
    return {name: [run for run in records if run["scenario_id"] == name] for name in names}


def _by_arm(records: Sequence[Record]) -> dict[str, list[Record]]:
    names = sorted({record["experiment"]["arm"] for record in records})
    return {name: [run for run in records if run["experiment"]["arm"] == name] for name in names}


def _settings(record: Record) -> str:
    return str(sorted(record["subject"]["settings"].items()))


def check_comparable(records: Sequence[Record]) -> None:
    """Refuse records that differ in more than the settings. This needs no grade.

    A ``CradleError`` says that a run is in the list twice, that one arm has two
    settings, or that the model pick, the harness, or the work differs.
    """
    refuse_repeats(records)
    for name in FIXED:
        _refuse_mix((record["subject"][name] for record in records), name)
    # A run that ended early does not know its version. That is no other version.
    versions = (record["subject"]["harness_version"] for record in records)
    _refuse_mix((version for version in versions if version), "harness_version")
    for arm, runs in _by_arm(records).items():
        _refuse_mix(map(_settings, runs), f"the settings of the arm {arm}")
    for scenario, runs in _by_scenario(records).items():
        _refuse_mix((run["subject"]["base_sha"] for run in runs), f"the base of {scenario}")
        _refuse_mix((run["inputs"]["brief"] for run in runs), f"the brief of {scenario}")


def _grade(record: Record, grader: Callable[[Record], Grade]) -> Grade:
    if record["status"] != "completed":
        return Grade(None, record["status_detail"], {})
    try:
        return grader(record)
    except (CradleError, SandboxError, OSError) as exc:
        return Grade(None, str(exc), {})


def grade_runs(records: Iterable[Record], grader: Callable[[Record], Grade]) -> list[Graded]:
    """Grade each completed run. One that cannot be graded does not stop the others.

    Returns:
        Every record with its grade, or with the reason that it has none.
    """
    return [Graded(record, _grade(record, grader)) for record in records]


def _broken_off(record: Record) -> int:
    return sum(row["http_status"] in NO_REPLY for row in record["requests"])


def _tokens(record: Record, fields: Sequence[str]) -> Spend:
    """Add up the host's log, so subagents and the calls of a compaction count.

    A call that broke off can still cost tokens, so the sum is then not known.

    Returns:
        The tokens of the fields in all replies.
    """
    answered = [row for row in record["requests"] if row["http_status"] == HTTP_OK]
    counts = [row[field] for row in answered for field in fields]
    whole = bool(counts) and None not in counts and not _broken_off(record)
    known = sum(count or 0 for count in counts)
    return Spend(known if whole else None, known)


def _spend(record: Record) -> dict[str, Spend]:
    cost, wall = (record["usage"][name] for name in ("cost_usd", "wall_seconds"))
    return {
        "cost_usd": Spend(cost, cost or 0),
        "fresh_tokens": _tokens(record, FRESH_FIELDS),
        "cache_read_tokens": _tokens(record, ("cache_read_tokens",)),
        "wall_seconds": Spend(wall, wall or 0),
    }


def _cost(spends: Sequence[Spend], accepted: int) -> Cost:
    known = round(sum(spend.known for spend in spends), DIGITS)
    missing = sum(spend.value is None for spend in spends)
    return {
        "total": None if missing else known,
        "per_accepted": None if missing or not accepted else round(known / accepted, DIGITS),
        "at_least": known,
        "runs_not_measured": missing,
    }


def _issues(run: Graded) -> dict[str, bool]:
    if run.record["status"] != "completed":
        return {}
    return {str(issue): passed for issue, passed in run.grade.issues.items()}


def _totals(runs: Sequence[Graded]) -> Totals:
    accepted = sum(sum(_issues(run).values()) for run in runs)
    spends = [_spend(run.record) for run in runs]
    return {
        "runs": len(runs),
        "accepted": accepted,
        "spend": {name: _cost([spend[name] for spend in spends], accepted) for name in spends[0]},
    }


def _run(run: Graded) -> Run:
    record, grade = run
    completed = record["status"] == "completed"
    contexts = [
        [row[field] for field in CONTEXT_FIELDS]
        for row in record["requests"]
        if row["http_status"] == HTTP_OK
    ]
    known = not _broken_off(record) and all(None not in context for context in contexts)
    return {
        "run_id": record["run_id"],
        "scenario": record["scenario_id"],
        "attempt": record["experiment"]["attempt"],
        "status": record["status"],
        "outcome": OUTCOMES[grade.accepted] if completed else NOT_COMPLETED,
        "reason": grade.reason,
        "issues": _issues(run),
        "spend": {name: spend.value for name, spend in _spend(record).items()},
        "requests": len(record["requests"]),
        "peak_context_tokens": max(map(sum, contexts), default=None) if known else None,
        "tokens_before_compactions": [row["tokens_before"] for row in record["compactions"]],
    }


def _arm(runs: Sequence[Graded]) -> Arm:
    scenarios = _by_scenario([run.record for run in runs])
    return {
        "settings": runs[0].record["subject"]["settings"],
        "total": _totals(runs),
        "scenarios": {
            name: _totals([run for run in runs if run.record["scenario_id"] == name])
            for name in scenarios
        },
        "runs": [_run(run) for run in runs],
    }


def _gaps(attempts: Sequence[int]) -> list[str]:
    pairs = [(low + 1, high - 1) for low, high in pairwise([0, *attempts]) if high - low > 1]
    return [
        f"attempt {first} is not here" if first == last else f"no attempts {first} to {last}"
        for first, last in pairs
    ]


def _missing_runs(records: Sequence[Record]) -> list[str]:
    """Find what the design of the experiment lacks. A lost attempt hides its result.

    Returns:
        One line for each gap.
    """
    arms = _by_arm(records)
    found = [] if len(arms) >= MIN_ARMS else [f"{len(arms)} arm, and {MIN_ARMS} are needed"]
    for scenario in _by_scenario(records):
        sizes = {}
        for arm, runs in arms.items():
            attempts = Counter(
                run["experiment"]["attempt"] for run in runs if run["scenario_id"] == scenario
            )
            place = f"{scenario} in the arm {arm}"
            sizes[arm] = attempts.total()
            if sizes[arm] < MIN_RUNS:
                found.append(f"{place}: {sizes[arm]} of {MIN_RUNS} runs")
            found += [f"{place}: {gap}" for gap in _gaps(sorted(attempts))]
            twice = sorted(attempt for attempt, count in attempts.items() if count > 1)
            found += [f"{place}: two runs say attempt {attempt}" for attempt in twice]
        if len(set(sizes.values())) > 1:
            found.append(f"{scenario}: the arms have different numbers of runs")
    return found


def _missing_values(run: Graded) -> list[str]:
    row = _run(run)
    found = [f"{name} is not measured" for name, value in row["spend"].items() if value is None]
    if row["outcome"] == OUTCOMES[None]:
        found.append(f"not graded: {row['reason']}")
    if run.record["subject"]["harness_version"] is None:
        found.append("the harness version is unknown")
    return [f"{row['run_id']}: {line}" for line in found]


def _notes(run: Graded) -> list[str]:
    record = run.record
    others = {row["model"] for row in record["requests"]} - {record["subject"]["model"]}
    unanswered = sum(row["http_status"] not in {HTTP_OK, *NO_REPLY} for row in record["requests"])
    found = [f"it called {model} too" for model in sorted(others)]
    if unanswered:
        found.append(f"{unanswered} requests got no good answer, and their tokens are not counted")
    if broken := _broken_off(record):
        found.append(f"{broken} requests broke off, and their tokens are unknown")
    if record["status"] in LIMITED:
        found.append(f"{record['status']}, and a record does not hold its limits")
    if any(row["tokens_before"] is None for row in record["compactions"]):
        found.append("the size before a compaction is unknown")
    return [f"{record['run_id']}: {line}" for line in found]


def _other_equipment(records: Sequence[Record]) -> list[str]:
    """Find runs of one scenario that did not start with the same tools and skills.

    Returns:
        One line for each scenario and kind.
    """
    return [
        f"{scenario}: the runs differ in {name}"
        for scenario, runs in _by_scenario(records).items()
        for name in ("tools", "skills")
        if len({frozenset(found) for run in runs if (found := run["inputs"][name]) is not None}) > 1
    ]


def _equal_arms(records: Sequence[Record]) -> list[str]:
    settings = {arm: _settings(runs[0]) for arm, runs in _by_arm(records).items()}
    count = Counter(settings.values())
    return [
        f"the arm {arm} is not the only one with its settings"
        for arm in settings
        if count[settings[arm]] > 1
    ]


def compare_arms(runs: Sequence[Graded]) -> Report:
    """Add up what each arm spent, and divide it by its accepted results.

    Returns:
        The report, with each thing that it lacks. ``check_comparable`` can refuse it.
    """
    records = [run.record for run in runs]
    check_comparable(records)
    incomplete = _missing_runs(records)
    notes = _equal_arms(records) + _other_equipment(records)
    for run in runs:
        incomplete += _missing_values(run)
        notes += _notes(run)
    return {
        "complete": not incomplete,
        "incomplete": incomplete,
        "notes": notes,
        "arms": {
            arm: _arm([run for run in runs if run.record["experiment"]["arm"] == arm])
            for arm in _by_arm(records)
        },
    }
