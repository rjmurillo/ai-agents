"""Scorer rubrics: sample sessions, condense them for a judge, ingest the verdicts.

A scorer is a rubric file plus settings in the judge configuration:
``passing_score``, ``sampling_rate``, ``max_sessions``, ``model``, and
``self_improvement``. The judge agent reads one condensed session and the
rubric, then returns one verdict. A verdict below the passing score becomes a
finding that carries the score and the reason.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

import yaml

from scripts.failure_classifier import redact_text
from scripts.friction_judge.findings import Cost, Finding, scrub_home, slug
from scripts.friction_judge.github_io import REPO_ROOT
from scripts.friction_judge.transcripts import (
    _THREAD_RE,
    iter_records,
    run_tokens,
    session_tokens,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from scripts.friction_judge.schema import (
        JsonObject,
        JsonValue,
        SampleRow,
        ScorerConfig,
        Verdict,
    )

WASTE_CLASSES = {
    "rework": "agent-prior-run",
    "iteration_cycles": "agent-prior-run",
    "information_gathering": "agent-prior-run",
    "flailing": "agent-prior-run",
    "failed_tool_calls": "agent-tool",
    "cost_to_human": "agent-requirements",
    "stage_overhead": "model-provider",
}
# The waste sources whose events are attempts: work done again, or a call that failed.
# The other sources count something else, such as a sleep, a re-read, or a human message.
EVENT_UNITS = {
    "rework": "rework_events",
    "iteration_cycles": "iteration_cycles_events",
    "failed_tool_calls": "failed_tool_calls_events",
}
# The attempts that are always repeats. A failed call that nobody repeats is not a retry.
REPEAT_SOURCES = frozenset({"rework", "iteration_cycles"})
VERDICT_FIELDS = (
    "session_id",
    "scorer",
    "label",
    "score",
    "reason",
    "waste_source",
    "stage",
    "count",
    "fixable_cause",
    "pattern",
    "incident",
)
INSUFFICIENT = "insufficient_evidence"
# A passing session has no pattern. A failing one that fits no named pattern is ``other``.
NO_PATTERN = "none"
OTHER_PATTERN = "other"
TEXT_FIELDS = tuple(f for f in VERDICT_FIELDS if f not in {"score", "count"})


def _draw(seed: str, session_id: str) -> float:
    # A repeatable number in [0, 1) for one session under one seed.
    digest = hashlib.sha256(f"{seed}:{session_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def sample_sessions(
    files: list[Path], priority_ids: set[str], rate: float, cap: int, seed: str
) -> list[tuple[Path, str]]:
    """Pick sessions to score: spend outliers first, then a seeded sample at ``rate``.

    Each session draws its own number from ``seed`` and its id, so a session's
    draw does not depend on which other sessions are in ``files``. Sessions under
    ``rate`` rank by draw, lowest first, so a binding ``cap`` does not favor the
    alphabetically first paths.

    Returns:
        Up to ``cap`` pairs of transcript path and the reason it was picked.
    """
    by_id = {f.stem: f for f in files}
    chosen = [(by_id[i], "spend-anomaly") for i in sorted(priority_ids) if i in by_id][:cap]
    rest = sorted(f for f in files if f.stem not in priority_ids)
    picked = sorted(
        (f for f in rest if _draw(seed, f.stem) < rate), key=lambda f: _draw(seed, f.stem)
    )
    chosen += [(f, "random") for f in picked[: max(0, cap - len(chosen))]]
    return chosen


def _text(content: JsonValue) -> str:
    if isinstance(content, list):
        return " ".join(
            text
            for block in content
            if isinstance(block, dict) and isinstance(text := block.get("text"), str)
        )
    return content if isinstance(content, str) else ""


def _record_lines(record: JsonObject, stamp: str) -> list[str]:
    message = record.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        blocks: list[JsonValue] = (
            content if isinstance(content, list) else [{"type": "text", "text": content}]
        )
        user = record.get("type") == "user"
        return [
            line
            for block in blocks
            if isinstance(block, dict) and (line := _block_line(stamp, block, user=user))
        ]
    return []


def _is_not_own(record: JsonObject) -> bool:
    # A subagent row, or a row that a resumed session repeats from its source session.
    return bool(record.get("isSidechain")) or "forkedFrom" in record


def condense(path: Path, start: str, end: str, max_chars: int = 60_000) -> tuple[str, str, str]:
    """A redacted, bounded view of one session for a judge: prompts, tool calls, errors, replies.

    Returns:
        The text and the first and last timestamps inside the window, subagents included.
    """
    lines: list[str] = []
    runs, stamps = _subagent_lines(path, start, end)
    for record in iter_records(path):
        stamp = record.get("timestamp")
        if not isinstance(stamp, str) or not start <= stamp < end or _is_not_own(record):
            continue
        stamps.append(stamp)
        lines.extend(_record_lines(record, stamp[:19]))
    # redact_text bounds its own input, so each line is redacted on its own.
    main = "\n".join(redact_text(line) for line in lines)
    subagents = "\n".join(redact_text(line) for line in runs)
    budget = max_chars - min(len(subagents), max_chars // 4)
    if len(main) > budget:
        head = budget // 3
        main = main[:head] + "\n[... middle of session cut ...]\n" + main[-(budget - head) :]
    if subagents:
        main += "\n\nSUBAGENT RUNS (most tokens first):\n" + subagents[: max_chars // 4]
    first = min(stamps)[:19] + "Z" if stamps else ""
    last = max(stamps)[:19] + "Z" if stamps else ""
    return main, first, last


def _block_line(stamp: str, block: JsonObject, *, user: bool) -> str:
    # One condensed line for a message block. A block kind the judge skips gives "".
    match block.get("type"):
        case "text":
            who, cap = ("USER", 600) if user else ("ASSISTANT", 400)
            return f"[{stamp}] {who}: {_text(block.get('text'))[:cap]}"
        case "tool_use":
            args = json.dumps(block.get("input"), ensure_ascii=False)[:300]
            return f"[{stamp}] TOOL {block.get('name')}: {args}"
        case "tool_result":
            body = _text(block.get("content"))
            if block.get("is_error"):
                return f"[{stamp}] ERROR: {body[:300]}"
            return f"[{stamp}] RESULT ok, {len(body)} chars"
        case _:
            return ""


class _SubagentStats(NamedTuple):
    first: str
    last: str
    brief: str
    calls: int
    errors: int


def _subagent_stats(sub: Path, start: str, end: str) -> _SubagentStats:
    first = last = brief = ""
    calls = errors = 0
    for record in iter_records(sub):
        stamp = record.get("timestamp")
        message = record.get("message")
        if not isinstance(stamp, str) or not start <= stamp < end or not isinstance(message, dict):
            continue
        first, last = min(first or stamp, stamp), max(last, stamp)
        content = message.get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if record.get("type") == "user" and not brief:
            brief = _text(content if isinstance(content, list) else [{"text": content}])[:200]
        calls += sum(b.get("type") == "tool_use" for b in blocks)
        errors += sum(b.get("type") == "tool_result" and bool(b.get("is_error")) for b in blocks)
    return _SubagentStats(first, last, brief, calls, errors)


def _subagent_lines(
    path: Path, start: str, end: str, limit: int = 40
) -> tuple[list[str], list[str]]:
    # One line per subagent run: tokens, tool calls, errors, and the start of its brief.
    folder = path.with_suffix("") / "subagents"
    rows: list[tuple[int, str]] = []
    stamps: list[str] = []
    for sub in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        stats = _subagent_stats(sub, start, end)
        if stats.first:
            stamps += [stats.first, stats.last]
            tokens = session_tokens(sub)
            summary = f"{tokens} tokens, {stats.calls} tool calls, {stats.errors} errors."
            rows.append(
                (tokens, f"[{stats.first[:19]}] {sub.stem}: {summary} Brief: {stats.brief}")
            )
    rows.sort(key=itemgetter(0), reverse=True)
    lines = [line for _, line in rows[:limit]]
    if len(rows) > limit:
        lines.append(f"... {len(rows) - limit} more subagent runs")
    return lines, stamps


def write_samples(
    samples: list[tuple[Path, str]], run_dir: Path, start: str, end: str, scorer: ScorerConfig
) -> list[SampleRow]:
    """Write one condensed file per sampled session.

    A session with no measured tokens in the window did no work a scorer can judge, and
    its cost would read as a measured zero, so it is left out.

    Returns:
        The brief rows, one per written session.
    """
    rows: list[SampleRow] = []
    measured = [
        (path, reason, tokens)
        for path, reason in samples
        if (tokens := run_tokens(path, start, end)) is not None
    ]
    for path, reason, tokens in measured:
        thread = _THREAD_RE.search(path.parent.name)
        out = run_dir / f"session-{path.stem}.txt"
        text, first, last = condense(path, start, end)
        out.write_text(text, encoding="utf-8")
        out.chmod(0o600)
        rows.append(
            {
                "session_id": path.stem,
                "thread": thread.group(1) if thread else None,
                "why_sampled": reason,
                "first_seen": first,
                "last_seen": last,
                "session_tokens": tokens,
                "condensed": str(out),
                "scorer": scorer["name"],
                "rubric": scorer["rubric"],
                "model": scorer["model"],
            }
        )
    return rows


class Pattern(NamedTuple):
    """One named cause from the rubric. The same cause gives the same name in every cycle."""

    name: str
    description: str
    fix: str


def rubric_patterns(rubric: Path) -> dict[str, Pattern]:
    """Read the pattern table from a rubric's front matter.

    Returns:
        The patterns by name, without the reserved ``none`` and ``other``.

    Raises:
        ValueError: The table is missing, or a name is not a unique lower-case slug.
    """
    try:
        front = yaml.safe_load(rubric.read_text(encoding="utf-8").split("---", 2)[1])
        rows = [
            Pattern(str(r["value"]), str(r["description"]), str(r["fix"]))
            for r in front["patterns"]
        ]
    except (OSError, IndexError, KeyError, TypeError, yaml.YAMLError) as exc:
        message = f"rubric {rubric} has no readable pattern table: {exc}"
        raise ValueError(message) from exc
    names = [row.name for row in rows]
    bad = [n for n in names if n != slug(n) or n in {NO_PATTERN, OTHER_PATTERN}]
    if bad or len(set(names)) != len(names):
        message = f"rubric {rubric} needs unique lower-case pattern names, got {names}"
        raise ValueError(message)
    return {row.name: row for row in rows}


def label_scores(rubric: Path) -> dict[str, float]:
    """Read the label table from a rubric's front matter: each label maps to one score.

    Returns:
        The score of each label the rubric defines.

    Raises:
        ValueError: The rubric is unreadable or has no ``labels`` table.
    """
    try:
        front = yaml.safe_load(rubric.read_text(encoding="utf-8").split("---", 2)[1])
        return {str(row["value"]): float(row["score"]) for row in front["labels"]}
    except (OSError, IndexError, KeyError, TypeError, ValueError, yaml.YAMLError) as exc:
        message = f"rubric {rubric} has no readable label table: {exc}"
        raise ValueError(message) from exc


def _label_problems(verdict: Verdict, labels: Mapping[str, float]) -> list[str]:
    if verdict["label"] not in labels:
        return [f"label must be one of {sorted(labels)}"]
    expected = labels[verdict["label"]]
    score = verdict["score"]
    if isinstance(score, (int, float)) and not math.isclose(score, expected):
        return [f"score {score} does not match label {verdict['label']}, which scores {expected}"]
    return []


def _contract_problems(verdict: Verdict, labels: Mapping[str, float]) -> list[str]:
    problems = _label_problems(verdict, labels)
    if not isinstance(verdict["score"], (int, float)) or not 0 <= verdict["score"] <= 1:
        problems.append("score must be a number from 0 to 1")
    if (
        verdict["label"] != INSUFFICIENT
        and verdict["waste_source"] not in WASTE_CLASSES
        and verdict["waste_source"] != "none"
    ):
        problems.append(f"waste_source must be one of {sorted(WASTE_CLASSES)} or none")
    if not isinstance(verdict["count"], int) or verdict["count"] < 0:
        problems.append("count must be a non-negative integer")
    return problems


def _pattern_problems(
    verdict: Verdict, patterns: Mapping[str, Pattern], *, failing: bool
) -> list[str]:
    allowed = [*sorted(patterns), OTHER_PATTERN]
    if failing and verdict["pattern"] not in allowed:
        return [f"pattern of a failing verdict must be one of {allowed}"]
    if failing and verdict["waste_source"] not in WASTE_CLASSES:
        return ["a failing verdict must name its waste_source"]
    if verdict["pattern"] not in {*allowed, NO_PATTERN}:
        return [f"pattern must be {NO_PATTERN} or one of {allowed}"]
    return []


def validate_verdict(verdict: Verdict, labels: Mapping[str, float]) -> list[str]:
    """Check one verdict against the verdict contract and the rubric's label table.

    ``labels`` maps each label to its one score (see ``label_scores``). A verdict
    whose score differs from its label's score is refused.

    Returns:
        One message per broken rule. A missing field is reported alone.
    """
    missing = [f"missing {name}" for name in VERDICT_FIELDS if name not in verdict]
    # The verdict comes from a model's JSON, so the TypedDict shape is not a guarantee.
    not_text = [
        f"{name} must be a string"
        for name in TEXT_FIELDS
        if name in verdict and not isinstance(verdict.get(name), str)
    ]
    return missing or not_text or _contract_problems(verdict, labels)


def fails(verdict: Verdict, scorer: ScorerConfig, labels: Mapping[str, float]) -> bool:
    """Tell whether a valid verdict of ``scorer`` is friction.

    Returns:
        True for a label below the passing score.
    """
    return (
        verdict["scorer"] == scorer["name"]
        and verdict["label"] != INSUFFICIENT
        and labels[verdict["label"]] < scorer["passing_score"]
    )


def waste_cost(sources: set[str], events: int, tokens: int) -> Cost:
    """The measured cost of failing sessions with the given waste sources.

    An event count is a cost only when one unit names every event. Otherwise the cost is
    the tokens of the sessions, an upper bound on the waste. ``Cost.tokens`` stays unset:
    it adds a second body line, and the loop would count the same tokens twice.

    Returns:
        The cost, in a unit that the factory loop knows.
    """
    source = next(iter(sources))
    if len(sources) == 1 and source in EVENT_UNITS:
        return Cost(unit=EVENT_UNITS[source], value=events)
    if sources <= REPEAT_SOURCES:
        return Cost(unit="retries", value=events)
    return Cost(unit="session_tokens", value=tokens)


def _incident_finding(
    incident: str,
    members: list[Verdict],
    scorer: ScorerConfig,
    context: tuple[dict[str, SampleRow], int],
) -> Finding:
    samples, scored = context
    lead = min(members, key=itemgetter("score"))
    sessions = [v["session_id"] for v in members]
    tokens = sum(int(samples[s]["session_tokens"]) for s in set(sessions))
    events = sum(v["count"] for v in members)
    return Finding(
        key=f"scorer:{slug(scorer['name'], 24)}:{incident}",
        friction_class=WASTE_CLASSES[lead["waste_source"]],
        title=(
            f"{lead['waste_source'].replace('_', ' ')} in {redact_text(lead['stage'])[:60]}: "
            f"{redact_text(lead['fixable_cause'])[:100]}"
        ),
        source=f"scorer:{scorer['name']}",
        cost=waste_cost({v["waste_source"] for v in members}, events, tokens),
        root_cause=redact_text(lead["fixable_cause"]),
        fix_detail=redact_text(lead["stage"])[:60],
        counts={
            "failed_runs": len(set(sessions)),
            "total_runs": scored,
            "scored_sessions": len(members),
            "waste_events": events,
            "session_tokens": tokens,
        },
        # A session with work only in its subagents has no first record of its own.
        first_seen=min(
            (first for s in sessions if (first := samples[s]["first_seen"])), default="unknown"
        ),
        last_seen=max(samples[s]["last_seen"] for s in sessions) or "unknown",
        ids=sessions,
        search_terms=[incident.replace("-", " ")],
        score={
            "scorer": scorer["name"],
            "label": lead["label"],
            "score": lead["score"],
            "passing_score": scorer["passing_score"],
            "reason": redact_text(lead["reason"])[:600],
        },
    )


def findings_from_verdicts(
    verdicts: list[Verdict], scorer: ScorerConfig, samples: dict[str, SampleRow]
) -> list[Finding]:
    """Check every verdict, then group the failing ones that fit no pattern by incident.

    A verdict that names a pattern is counted over many cycles in ``recurrence``.
    ``samples`` maps a session id to its sample row (tokens and time span). A
    finding's run rate is the sessions that show the pattern over the distinct
    sessions this scorer scored, passing and failing verdicts alike.

    Returns:
        One finding per incident.

    Raises:
        ValueError: A verdict breaks the verdict contract, scores differently from its
            label in the scorer's rubric, or names an unsampled session.
    """
    labels = label_scores(REPO_ROOT / scorer["rubric"])
    patterns = rubric_patterns(REPO_ROOT / scorer["rubric"])
    groups: dict[str, list[Verdict]] = defaultdict(list)
    for verdict in verdicts:
        problems = validate_verdict(verdict, labels)
        failing = not problems and fails(verdict, scorer, labels)
        problems = problems or _pattern_problems(verdict, patterns, failing=failing)
        if problems:
            message = f"verdict for {verdict.get('session_id')}: {'; '.join(problems)}"
            raise ValueError(message)
        if verdict["session_id"] not in samples:
            message = (
                f"verdict names session {verdict['session_id']}, which this cycle did not sample"
            )
            raise ValueError(message)
        if failing and verdict["pattern"] == OTHER_PATTERN:
            groups[slug(scrub_home(redact_text(verdict["incident"])), 60)].append(verdict)
    scored = len({v["session_id"] for v in verdicts})
    return [
        _incident_finding(name, members, scorer, (samples, scored))
        for name, members in groups.items()
    ]
