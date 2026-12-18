"""Scorer rubrics: sample sessions, condense them for a judge, ingest the verdicts.

A scorer is a rubric file plus settings in the judge configuration:
``passing_score``, ``sampling_rate``, ``max_sessions``, ``model``, and
``self_improvement``. The judge agent reads one condensed session and the
rubric, then returns one verdict. A verdict below the passing score becomes a
finding that carries the score and the reason.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.failure_classifier import redact_text
from scripts.friction_judge.findings import Cost, Finding, slug
from scripts.friction_judge.transcripts import _THREAD_RE, iter_records, session_tokens

WASTE_CLASSES = {
    "rework": "agent-prior-run",
    "iteration_cycles": "agent-prior-run",
    "information_gathering": "agent-prior-run",
    "flailing": "agent-prior-run",
    "failed_tool_calls": "agent-tool",
    "cost_to_human": "agent-requirements",
    "stage_overhead": "model-provider",
}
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
    "incident",
)
INSUFFICIENT = "insufficient_evidence"


def sample_sessions(
    files: list[Path], priority_ids: set[str], rate: float, cap: int, seed: str
) -> list[tuple[Path, str]]:
    """Pick sessions to score: spend outliers first, then a seeded random sample at ``rate``."""
    by_id = {f.stem: f for f in files}
    chosen = [(by_id[i], "spend-anomaly") for i in sorted(priority_ids) if i in by_id][:cap]
    rest = sorted(f for f in files if f.stem not in priority_ids)
    rng = random.Random(seed)
    picked = [f for f in rest if rng.random() < rate]
    chosen += [(f, "random") for f in picked[: max(0, cap - len(chosen))]]
    return chosen


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and isinstance(b.get("text"), str)
        )
    return ""


def condense(path: Path, start: str, end: str, max_chars: int = 60_000) -> tuple[str, str, str]:
    """A redacted, bounded view of one session for a judge: prompts, tool calls, errors, replies.

    Returns the text and the first and last record timestamps inside the window.
    """
    lines: list[str] = []
    stamps: list[str] = []
    for record in iter_records(path):
        stamp = record.get("timestamp")
        if (
            not isinstance(stamp, str)
            or not start <= stamp < end
            or record.get("isSidechain") is True
        ):
            continue
        stamps.append(stamp)
        message = record.get("message")
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content}]
        user = record.get("type") == "user"
        lines.extend(
            line
            for block in blocks
            if isinstance(block, dict) and (line := _block_line(stamp[:19], user, block))
        )
    # redact_text bounds its own input, so each line is redacted on its own.
    main = "\n".join(redact_text(line) for line in lines)
    subagents = "\n".join(redact_text(line) for line in _subagent_lines(path, start, end))
    budget = max_chars - min(len(subagents), max_chars // 4)
    if len(main) > budget:
        head = budget // 3
        main = main[:head] + "\n[... middle of session cut ...]\n" + main[-(budget - head) :]
    text = main + (
        "\n\nSUBAGENT RUNS (most tokens first):\n" + subagents[: max_chars // 4]
        if subagents
        else ""
    )
    first = min(stamps)[:19] + "Z" if stamps else ""
    last = max(stamps)[:19] + "Z" if stamps else ""
    return text, first, last


def _block_line(stamp: str, user: bool, block: dict[str, Any]) -> str | None:
    """One condensed line for a message block, or None for a block kind the judge skips."""
    kind = block.get("type")
    if kind == "text":
        who, cap = ("USER", 600) if user else ("ASSISTANT", 400)
        return f"[{stamp}] {who}: {_text(block.get('text'))[:cap]}"
    if kind == "tool_use":
        args = json.dumps(block.get("input"), ensure_ascii=False)[:300]
        return f"[{stamp}] TOOL {block.get('name')}: {args}"
    if kind == "tool_result":
        body = _text(block.get("content"))
        if block.get("is_error") is True:
            return f"[{stamp}] ERROR: {body[:300]}"
        return f"[{stamp}] RESULT ok, {len(body)} chars"
    return None


def _subagent_lines(path: Path, start: str, end: str, limit: int = 40) -> list[str]:
    """One line per subagent run: tokens, tool calls, errors, and the start of its brief."""
    folder = path.with_suffix("") / "subagents"
    rows = []
    for sub in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        calls = errors = 0
        brief = ""
        first = ""
        for record in iter_records(sub):
            stamp = record.get("timestamp")
            if (
                not isinstance(stamp, str)
                or not start <= stamp < end
                or not isinstance(record.get("message"), dict)
            ):
                continue
            first = first or stamp
            content = record["message"].get("content")
            if record.get("type") == "user" and not brief:
                brief = _text(content if isinstance(content, list) else [{"text": content}])[:200]
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    calls += 1
                if (
                    isinstance(block, dict)
                    and block.get("type") == "tool_result"
                    and block.get("is_error") is True
                ):
                    errors += 1
        if first:
            tokens = session_tokens(sub)
            rows.append(
                (
                    tokens,
                    f"[{first[:19]}] {sub.stem}: {tokens} tokens, {calls} tool calls, "
                    f"{errors} errors. Brief: {brief}",
                )
            )
    rows.sort(key=lambda row: row[0], reverse=True)
    return [line for _, line in rows[:limit]] + (
        [f"... {len(rows) - limit} more subagent runs"] if len(rows) > limit else []
    )


def write_samples(
    samples: list[tuple[Path, str]], run_dir: Path, start: str, end: str, scorer: dict[str, Any]
) -> list[dict[str, Any]]:
    """Write one condensed file per sampled session and return the brief rows."""
    rows = []
    for path, reason in samples:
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
                "session_tokens": session_tokens(path),
                "condensed": str(out),
                "scorer": scorer["name"],
                "rubric": scorer["rubric"],
                "model": scorer["model"],
            }
        )
    return rows


def validate_verdict(verdict: dict[str, Any]) -> list[str]:
    problems = [f"missing {name}" for name in VERDICT_FIELDS if name not in verdict]
    if problems:
        return problems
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


def findings_from_verdicts(
    verdicts: list[dict[str, Any]], scorer: dict[str, Any], samples: dict[str, dict[str, Any]]
) -> list[Finding]:
    """Group failing verdicts by incident key; each group becomes one finding.

    ``samples`` maps a session id to its sample row (tokens and time span).

    Raises:
        ValueError: A verdict breaks the verdict contract or names an unsampled session.
    """
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for verdict in verdicts:
        problems = validate_verdict(verdict)
        if problems:
            raise ValueError(f"verdict for {verdict.get('session_id')}: {'; '.join(problems)}")
        if verdict["session_id"] not in samples:
            raise ValueError(
                f"verdict names session {verdict['session_id']}, which this cycle did not sample"
            )
        failing = verdict["score"] < scorer["passing_score"]
        if (
            verdict["scorer"] == scorer["name"]
            and verdict["label"] != INSUFFICIENT
            and failing
            and verdict["waste_source"] in WASTE_CLASSES
        ):
            groups[slug(verdict["incident"], 60)].append(verdict)
    findings = []
    for incident, members in groups.items():
        lead = min(members, key=lambda v: v["score"])
        sessions = [v["session_id"] for v in members]
        findings.append(
            Finding(
                key=f"scorer:{slug(scorer['name'], 24)}:{incident}",
                friction_class=WASTE_CLASSES[lead["waste_source"]],
                title=(
                    f"{lead['waste_source'].replace('_', ' ')} in {lead['stage']}: "
                    f"{redact_text(lead['fixable_cause'])[:100]}"
                ),
                source=f"scorer:{scorer['name']}",
                cost=Cost(
                    unit=f"{lead['waste_source']}_events", value=sum(v["count"] for v in members)
                ),
                root_cause=redact_text(lead["fixable_cause"]),
                counts={
                    "scored_sessions": len(members),
                    "waste_events": sum(v["count"] for v in members),
                    "session_tokens": sum(int(samples[s]["session_tokens"]) for s in sessions),
                },
                first_seen=min(samples[s]["first_seen"] for s in sessions) or "unknown",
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
        )
    return findings
