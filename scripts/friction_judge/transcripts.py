"""Agent friction from session transcripts: tool failures that recur across runs.

A failure one session hits once is noise. The same normalized failure across
several sessions is friction between agents and a tool, or between agents and
their own prior runs: each new run pays it again. The failure signals come from
the shared classifier in ``scripts/failure_classifier``; this module only
groups them across sessions.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.failure_classifier import (
    SHELL_TOOLS,
    events_from_records,
    failure_fingerprint,
    is_denial,
    redact_text,
)
from scripts.failure_classifier.failure_noise import is_self_inflicted
from scripts.friction_judge.findings import Cost, Finding

MAX_LINE_CHARS = 4 * 1024 * 1024
_EXIT_LINE = re.compile(r"^\s*exit code \d+\s*$", re.IGNORECASE)
# A sandbox runner (context-mode ctx_execute) reports the inline program's own exit first.
_SANDBOX_EXIT_LINE = re.compile(r"^\s*exit \d+ \u00b7 [\d.]+ ?[KMG]?B\s*$", re.IGNORECASE)
_CAUSE_LINE = re.compile(r"^\s*(?:STOP|ERROR|FATAL)\s*:", re.IGNORECASE)
_THREAD_RE = re.compile(r"-t3-([0-9a-f]{8})-")


class TranscriptsUnavailableError(RuntimeError):
    """The transcript root is not set or holds no matching project."""


def transcript_files(root: Path, slug_contains: list[str], since: datetime) -> list[Path]:
    """Top-level session transcripts in matching project directories, changed since ``since``.

    Raises:
        TranscriptsUnavailableError: ``root`` has no projects directory or no project matches.
    """
    projects = root / "projects"
    if not projects.is_dir():
        raise TranscriptsUnavailableError(f"no projects directory under {root}")
    dirs = [d for d in projects.iterdir() if d.is_dir() and any(s in d.name for s in slug_contains)]
    if not dirs:
        raise TranscriptsUnavailableError(f"no project directory name contains {slug_contains}")
    cutoff = since.timestamp()
    return sorted(f for d in dirs for f in d.glob("*.jsonl") if f.stat().st_mtime >= cutoff)


def iter_records(path: Path) -> Iterator[dict[str, Any]]:
    """Decoded JSON objects, one per line. Oversized or malformed lines are skipped."""
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if len(line) > MAX_LINE_CHARS:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                yield record


def _in_window(record: Mapping[str, Any], start: str, end: str) -> bool:
    stamp = record.get("timestamp")
    return isinstance(stamp, str) and start <= stamp < end


def session_tokens(path: Path, since: str = "") -> int:
    """Total tokens a session used: input, output, cache read, and cache write.

    A transcript repeats one assistant message's usage on every content block,
    so each message id counts once. With ``since``, only records at or after
    that ISO timestamp count.
    """
    seen: set[str] = set()
    total = 0
    for record in iter_records(path):
        message = record.get("message")
        if record.get("type") != "assistant" or not isinstance(message, dict):
            continue
        stamp = record.get("timestamp")
        if since and (not isinstance(stamp, str) or stamp < since):
            continue
        usage = message.get("usage")
        message_id = message.get("id")
        if not isinstance(usage, dict) or not isinstance(message_id, str) or message_id in seen:
            continue
        seen.add(message_id)
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        ):
            value = usage.get(name)
            if isinstance(value, int):
                total += value
    return total


def run_tokens(session_file: Path, since: str = "") -> int:
    """Tokens of one run: the session transcript plus its subagent transcripts."""
    total = session_tokens(session_file, since)
    subagents = session_file.with_suffix("") / "subagents"
    if subagents.is_dir():
        total += sum(session_tokens(f, since) for f in sorted(subagents.glob("*.jsonl")))
    return total


def failure_key(tool: str, error: str, command: str | None) -> str | None:
    """The fingerprint of a failure worth counting, or None for noise.

    A shell failure's first line is often only ``Exit code N``; the cause sits
    below it. A script that prints a ``KEY: value`` report names the cause on a
    ``STOP:`` or ``ERROR:`` line, so that line wins when present. Noise returns
    None: self-inflicted shell failures (the agent's own scratch code, verdict
    lines) and inline programs that a sandbox runner ran and that exited nonzero.
    """
    lines = [line for line in error.splitlines() if line.strip()]
    if tool in SHELL_TOOLS and command and is_self_inflicted(command, error):
        return None
    if lines and _SANDBOX_EXIT_LINE.match(lines[0]):
        return None
    while lines and _EXIT_LINE.match(lines[0]):
        lines.pop(0)
    cause = next((line for line in lines if _CAUSE_LINE.match(line)), None)
    return failure_fingerprint(tool, cause or "\n".join(lines))


@dataclass
class _Cluster:
    occurrences: int = 0
    denials: int = 0
    sessions: set[str] = field(default_factory=set)
    threads: set[str] = field(default_factory=set)
    first: str = ""
    last: str = ""


def tool_failure_findings(
    files: list[Path], start: str, end: str, min_sessions: int, min_occurrences: int
) -> tuple[list[Finding], int]:
    """Group failed tool calls by fingerprint across sessions.

    ``start`` and ``end`` are ISO timestamps; only records inside the window count.
    Returns the findings and the number of sessions that had records in the window.
    """
    clusters: dict[str, _Cluster] = {}
    sessions_read = 0
    for path in files:
        records = [r for r in iter_records(path) if _in_window(r, start, end)]
        if not records:
            continue
        sessions_read += 1
        stamps = [r["timestamp"] for r in records]
        thread = _THREAD_RE.search(path.parent.name)
        for event in events_from_records(records):
            if event.ok:
                continue
            key = failure_key(event.tool, event.error, event.input)
            if key is None:
                continue
            cluster = clusters.setdefault(key, _Cluster())
            cluster.occurrences += 1
            cluster.denials += int(is_denial(event.error))
            cluster.sessions.add(path.stem)
            if thread:
                cluster.threads.add(thread.group(1))
            cluster.first = min(cluster.first or stamps[0], min(stamps))
            cluster.last = max(cluster.last, max(stamps))
    findings = []
    for key, cluster in clusters.items():
        if len(cluster.sessions) < min_sessions or cluster.occurrences < min_occurrences:
            continue
        tool, _, line = key.partition("|")
        line = redact_text(line)
        denial = cluster.denials * 2 >= cluster.occurrences
        digest = hashlib.sha256(key.encode()).hexdigest()[:12]
        findings.append(
            Finding(
                key=f"transcripts:tool-failure:{digest}",
                friction_class="agent-requirements" if denial else "agent-tool",
                title=f"{tool} fails with `{line[:90]}` across {len(cluster.sessions)} sessions",
                source="transcripts",
                cost=Cost(unit="failed_tool_calls", value=cluster.occurrences),
                root_cause=(
                    f"The normalized failure `{tool}|{line}` recurs in "
                    f"{len(cluster.sessions)} sessions "
                    f"from {len(cluster.threads)} T3 threads. "
                    + (
                        "Most hits are permission or policy denials: "
                        "agents keep trying an action a rule blocks, "
                        "so the instruction that leads them there is missing or unclear."
                        if denial
                        else "Each new run pays for the same failure again: "
                        "no skill, script, or rule "
                        "carries the fix forward."
                    )
                ),
                counts={
                    "failed_tool_calls": cluster.occurrences,
                    "sessions": len(cluster.sessions),
                    "t3_threads": len(cluster.threads),
                    "denials": cluster.denials,
                },
                first_seen=cluster.first[:19] + "Z",
                last_seen=cluster.last[:19] + "Z",
                ids=sorted(f"thread:{t}" for t in cluster.threads)[:10]
                + sorted(cluster.sessions)[:10],
                search_terms=[line[:60]],
            )
        )
    findings.sort(key=lambda f: f.cost.value, reverse=True)
    return findings, sessions_read
