"""Count one scorer pattern over the judge cycles of a sliding window.

A cycle scores a few sessions, so no single cycle can show that a problem repeats.
Each ledger record therefore keeps one row for every session it scored, passing
sessions too. ``scan`` copies the rows inside the count window to the run directory.
``ingest`` adds the rows of this cycle and counts:

- ``failed_runs``: the distinct sessions that show the pattern.
- ``total_runs``: the distinct sessions that the scorer scored.

One start time bounds both counts. It is the start of the count window, or the last
time an issue for the pattern closed, whichever is later. A closed issue means that a
fix landed or that the pattern was refused, so older sessions no longer count.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from scripts.failure_classifier import redact_text
from scripts.friction_judge import scorers
from scripts.friction_judge.findings import (
    KEY_MARKER_RE,
    MAX_IDS,
    PATTERN_KEY_RE,
    Finding,
    is_counted_key,
    is_pattern_key,
    scrub_home,
    slug,
)
from scripts.friction_judge.github_io import REPO_ROOT
from scripts.friction_judge.ledger import (
    TrustedAuthors,
    closed_ledger_history,
    find_ledger,
    ledger_history,
)
from scripts.friction_judge.sources import iso_z

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable
    from pathlib import Path

    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import (
        Config,
        CycleRecord,
        PatternReport,
        Recurrence,
        SampleRow,
        ScoredRow,
        ScorerConfig,
        Verdict,
    )

FILE_NAME = "recurrence.json"
VERSION = 1


class RecurrenceFileError(RuntimeError):
    """The run directory has no recurrence file that this judge can read."""

    def __init__(self, path: Path) -> None:
        super().__init__(
            f"{path} is missing or has another version; run scan again in a new run directory"
        )


class Period(NamedTuple):
    """What ``report`` counts: the first scored sessions between two UTC times."""

    since: str | None = None
    until: str | None = None
    sessions: int | None = None


class Tally(NamedTuple):
    """The sessions behind one pattern's run rate, both since the same time."""

    failing: list[ScoredRow]
    scored: list[str]

    @property
    def failed_ids(self) -> list[str]:
        return list(dict.fromkeys(row["session_id"] for row in self.failing))


def pattern_key(scorer: str, pattern: str) -> str:
    return f"scorer:{slug(scorer, 24)}:pattern:{pattern}"


def history_rows(history: Iterable[CycleRecord]) -> list[ScoredRow]:
    """Read the scored sessions of each cycle record. An older record has none.

    Returns:
        The rows in ledger order.
    """
    return [row for record in history for row in record.get("scored", ())]


def tally(rows: Iterable[ScoredRow], key: str, since: str, sessions: int | None = None) -> Tally:
    """Count the pattern ``key`` over the sessions first seen at or after ``since``.

    A session that two cycles scored counts once in each number. A session that the
    scorer could not judge counts in neither. ``sessions`` keeps only the first so many
    scored sessions, so two periods can be compared at equal size.

    Returns:
        The failing rows and the ids of all scored sessions, oldest first.

    Raises:
        ValueError: ``key`` is not a pattern key.
    """
    match = PATTERN_KEY_RE.fullmatch(key)
    if match is None:
        message = f"{key!r} is not a pattern key (scorer:<scorer>:pattern:<pattern>)"
        raise ValueError(message)
    scorer, pattern = match.groups()
    mine = sorted(
        (
            r
            for r in rows
            if slug(r["scorer"], 24) == scorer
            and r["first_seen"] >= since
            and r["pattern"] != scorers.INSUFFICIENT
        ),
        key=itemgetter("first_seen", "session_id"),
    )
    scored = list(dict.fromkeys(r["session_id"] for r in mine))[:sessions]
    kept = set(scored)
    failing = [r for r in mine if r["pattern"] == pattern and r["session_id"] in kept]
    return Tally(failing, scored)


def restarts_between(
    gh: GitHub, label: str, trusted: TrustedAuthors, period: tuple[str, str]
) -> dict[str, str]:
    """Find the counted issues of a trusted author that closed inside ``period``.

    Returns:
        The last close time of each counted key.
    """
    start, end = period
    restarts: dict[str, str] = {}
    for issue in gh.list_issues(label=label, state="closed"):
        closed = issue.get("closedAt") or ""
        if not start <= closed < end or not trusted.trusts(issue.get("author", "")):
            continue
        if key := held_key(gh.issue_body(int(issue["number"]))):
            restarts[key] = max(closed, restarts.get(key, ""))
    return restarts


def held_key(body: str) -> str | None:
    """Read the counted key that an issue holds. A quoted marker further down holds nothing.

    Returns:
        The key, or None when the body does not start with the marker of a counted key.
    """
    marker = KEY_MARKER_RE.match(body.lstrip())
    return marker[1] if marker and is_counted_key(marker[1]) else None


def read_rows(
    gh: GitHub, config: Config, history: list[CycleRecord], period: tuple[str, str]
) -> list[ScoredRow]:
    """Read the rows in ``period``, also from a ledger closed in it.

    A row is in the period when it starts at or after its start and ends before its end.

    Returns:
        The rows of the closed ledgers, then the rows of ``history``.
    """
    start, end = period
    rows = history_rows([*closed_ledger_history(gh, config, start), *history])
    return [row for row in rows if start <= row["first_seen"] and row["last_seen"] < end]


def read_state(
    gh: GitHub,
    config: Config,
    ledger: tuple[tuple[int, str] | None, list[CycleRecord]],
    end: datetime,
) -> Recurrence:
    """Collect what the counts need from GitHub, so that ``ingest`` reads no network.

    ``ledger`` is the open ledger and its records. ``end`` is the end of this scan.

    Returns:
        The state that ``write_state`` stores in the run directory.
    """
    found, history = ledger
    count_start = iso_z(end - timedelta(hours=config["window"]["recurrence_hours"]))
    period = (count_start, iso_z(end))
    trusted = TrustedAuthors(gh, config, found)
    return {
        "schema_version": VERSION,
        "count_start": count_start,
        "count_end": period[1],
        "restarts": restarts_between(gh, config["label"], trusted, period),
        "rows": read_rows(gh, config, history, period),
    }


def write_state(run_dir: Path, state: Recurrence) -> None:
    path = run_dir / FILE_NAME
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def load_state(run_dir: Path) -> Recurrence:
    """Read the state that ``scan`` wrote.

    Returns:
        The state.

    Raises:
        RecurrenceFileError: An older judge scanned this run directory.
    """
    path = run_dir / FILE_NAME
    if path.is_file():
        state: Recurrence = json.loads(path.read_text(encoding="utf-8"))
        if state.get("schema_version") == VERSION:
            return state
    raise RecurrenceFileError(path)


def since(state: Recurrence, key: str) -> str:
    return max(state["count_start"], state["restarts"].get(key, ""))


def score_cycle(
    verdicts: list[Verdict],
    scorer: ScorerConfig,
    samples: dict[str, SampleRow],
    state: Recurrence,
) -> tuple[list[Finding], list[ScoredRow]]:
    """Turn one scorer's verdicts into findings and into the rows the ledger keeps.

    A verdict that names a pattern counts with the earlier cycles. A verdict that names
    ``other`` stays a finding for its own incident in this cycle.

    Returns:
        The findings, and one row for each verdict.

    Raises:
        ValueError: Two verdicts of the scorer name one session.
    """
    rubric = REPO_ROOT / scorer["rubric"]
    # This call also checks every verdict, so the lines below read valid fields only.
    found = scorers.findings_from_verdicts(verdicts, scorer, samples)
    repeated = [i for i, n in Counter(v["session_id"] for v in verdicts).items() if n > 1]
    if repeated:
        message = f"more than one verdict from {scorer['name']} for sessions {repeated}"
        raise ValueError(message)
    labels = scorers.label_scores(rubric)
    rows = [
        _row(v, samples[v["session_id"]], failing=scorers.fails(v, scorer, labels))
        for v in verdicts
    ]
    for name, pattern in scorers.rubric_patterns(rubric).items():
        key = pattern_key(scorer["name"], name)
        counted = tally([*state["rows"], *rows], key, since(state, key))
        if counted.failing:
            found.append(_finding(key, pattern, counted, scorer, state))
    return found, rows


def quiet_findings(
    config: Config, state: Recurrence, scored: Iterable[ScoredRow], keys: Collection[str]
) -> list[Finding]:
    """Count the patterns in ``keys`` that ``score_cycle`` gave no finding for.

    Their failed sessions left the window, so an open issue must show the lower count.

    Returns:
        One finding for each key that a rubric still names.
    """
    found = []
    for scorer in config["scorers"]:
        for name, pattern in scorers.rubric_patterns(REPO_ROOT / scorer["rubric"]).items():
            key = pattern_key(scorer["name"], name)
            if key in keys:
                counted = tally([*state["rows"], *scored], key, since(state, key))
                found.append(_finding(key, pattern, counted, scorer, state))
    return found


def _row(verdict: Verdict, sample: SampleRow, *, failing: bool) -> ScoredRow:
    unjudged = verdict["label"] == scorers.INSUFFICIENT
    passed = scorers.INSUFFICIENT if unjudged else scorers.NO_PATTERN
    incident = (
        verdict["incident"] if failing and verdict["pattern"] == scorers.OTHER_PATTERN else ""
    )
    return {
        "session_id": scrub_home(verdict["session_id"]),
        "scorer": verdict["scorer"],
        "pattern": verdict["pattern"] if failing else passed,
        # The ledger is public. Only ``other`` needs text that a model wrote, for its key.
        "incident": slug(scrub_home(redact_text(incident)), 60) if incident else "",
        "waste_source": verdict["waste_source"] if failing else "none",
        "count": verdict["count"] if failing else 0,
        "session_tokens": int(sample["session_tokens"]),
        "first_seen": sample["first_seen"],
        "last_seen": sample["last_seen"],
    }


def _distinct_spans(rows: Iterable[ScoredRow]) -> list[ScoredRow]:
    # The first cycle on a new ledger reads a longer window again, so two rows of one
    # session can cover the same work. Keep the larger one, so the cost counts it once.
    kept: dict[str, list[ScoredRow]] = defaultdict(list)
    for row in sorted(rows, key=itemgetter("session_tokens"), reverse=True):
        larger = kept[row["session_id"]]
        if all(
            row["last_seen"] < other["first_seen"] or other["last_seen"] < row["first_seen"]
            for other in larger
        ):
            larger.append(row)
    return [row for spans in kept.values() for row in spans]


def _finding(
    key: str, pattern: scorers.Pattern, counted: Tally, scorer: ScorerConfig, state: Recurrence
) -> Finding:
    rows, ids = counted.failing, counted.failed_ids
    spans = _distinct_spans(rows)
    tokens = sum(r["session_tokens"] for r in spans)
    events = sum(r["count"] for r in spans)
    # With no failing session left there is no waste source, and each source costs 0.
    sources = Counter(r["waste_source"] for r in spans) or Counter(["rework"])
    main_source = min(sources, key=lambda name: (-sources[name], name))
    return Finding(
        key=key,
        friction_class=scorers.WASTE_CLASSES[main_source],
        title=f"{pattern.name.replace('-', ' ')}: {pattern.fix}",
        source=f"scorer:{scorer['name']}",
        cost=scorers.waste_cost(set(sources), events, tokens),
        root_cause=pattern.description,
        fix_detail=pattern.fix,
        counts={
            "failed_runs": len(ids),
            "total_runs": len(counted.scored),
            "waste_events": events,
            "session_tokens": tokens,
        },
        first_seen=min((r["first_seen"] for r in rows), default=since(state, key)),
        last_seen=max((r["last_seen"] for r in rows), default=state["count_end"]),
        ids=ids,
        evidence=_evidence(key, counted, state),
        search_terms=[],
        score={
            "scorer": scorer["name"],
            "pattern": pattern.name,
            "passing_score": scorer["passing_score"],
        },
    )


def _evidence(key: str, counted: Tally, state: Recurrence) -> list[str]:
    # Every failing session is in the record ids. The newest also say what happened.
    lines = [
        (
            f"Count window: {since(state, key)} to {state['count_end']}, for the failed and the "
            "total sessions. A session counts once, also when two cycles scored it."
        ),
        (
            "All counted sessions are in the `scored` rows of the judge ledger. "
            f"`python -m scripts.friction_judge recurrence --key {key}` lists them."
        ),
    ]
    latest = {r["session_id"]: r for r in counted.failing}
    lines += [
        f"Session `{row['session_id']}` ({row['first_seen']}): {row['waste_source']}"
        for row in list(latest.values())[-MAX_IDS:]
    ]
    return lines


def recurred(rows: Iterable[ScoredRow], duplicates: dict[str, int]) -> list[int]:
    """The open pattern issues that failed again in this cycle.

    Returns:
        The issue numbers, sorted.
    """
    seen = {pattern_key(r["scorer"], r["pattern"]) for r in rows}
    return sorted({n for key, n in duplicates.items() if is_pattern_key(key) and key in seen})


def report(
    config: Config,
    gh: GitHub,
    now: datetime,
    key: str,
    period: Period,
) -> PatternReport:
    """List the sessions behind a pattern's count, for a person or the live check.

    Without a start time, the count starts where ``ingest`` started it for a scan at the
    end time, so a count that ends at a merge gives the numbers from before the fix. With
    a start time, a session that also has an earlier row is left out, so the counts from
    before and after a merge share no session.

    Returns:
        Both counts, with every session id.

    Raises:
        ValueError: ``key`` is not a pattern key, or the number of sessions is below 1.
    """
    start, end, sessions = period
    if sessions is not None and sessions < 1:
        message = f"the number of sessions must be 1 or more, got {sessions}"
        raise ValueError(message)
    found = find_ledger(gh, config)
    history = ledger_history(gh, found)
    end = end or iso_z(now)
    if start is None:
        moment = datetime.fromisoformat(end)
        state = read_state(gh, config, (found, history), moment)
        start, rows = since(state, key), state["rows"]
    else:
        window = timedelta(hours=config["window"]["recurrence_hours"])
        lookback = iso_z(datetime.fromisoformat(start) - window)
        rows = read_rows(gh, config, history, (lookback, end))
        earlier = {row["session_id"] for row in rows if row["first_seen"] < start}
        rows = [row for row in rows if row["session_id"] not in earlier]
    counted = tally(rows, key, start, sessions)
    return {
        "key": key,
        "since": start,
        "until": end,
        "failed_runs": len(counted.failed_ids),
        "total_runs": len(counted.scored),
        "failed_sessions": counted.failed_ids,
        "scored_sessions": counted.scored,
    }
