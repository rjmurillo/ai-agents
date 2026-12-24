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
from typing import TYPE_CHECKING

from scripts.failure_classifier import (
    SHELL_TOOLS,
    events_from_records,
    failure_fingerprint,
    is_denial,
    redact_text,
)
from scripts.failure_classifier.failure_noise import is_self_inflicted
from scripts.friction_judge.findings import Cost, Finding

if TYPE_CHECKING:
    from collections.abc import Iterator
    from datetime import datetime
    from pathlib import Path

    from scripts.failure_classifier.classifier import FailureEvent
    from scripts.friction_judge.schema import JsonObject

MAX_LINE_CHARS = 4 * 1024 * 1024
_EXIT_LINE = re.compile(r"^\s*exit code \d+\s*$", re.IGNORECASE)
# A sandbox runner (context-mode ctx_execute) reports the inline program's own exit first.
_SANDBOX_EXIT_LINE = re.compile(r"^\s*exit \d+ \u00b7 [\d.]+ ?[KMG]?B\s*$", re.IGNORECASE)
_CAUSE_LINE = re.compile(r"^\s*(?:STOP|ERROR|FATAL)\s*:", re.IGNORECASE)
_THREAD_RE = re.compile(r"-t3-([0-9a-f]{8})-")
# Fresh tokens, the same measure as the hub spend finding: cache reads do not count.
_TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
)


class TranscriptsUnavailableError(RuntimeError):
    """The transcript root is not set or holds no matching project."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def transcript_files(root: Path, slug_contains: list[str], since: datetime) -> list[Path]:
    """Top-level session transcripts in matching project directories, changed since ``since``.

    Returns:
        The matching ``*.jsonl`` files, sorted by path.

    Raises:
        TranscriptsUnavailableError: ``root`` has no projects directory or no project matches.
    """
    projects = root / "projects"
    if not projects.is_dir():
        message = f"no projects directory under {root}"
        raise TranscriptsUnavailableError(message)
    dirs = [d for d in projects.iterdir() if d.is_dir() and any(s in d.name for s in slug_contains)]
    if not dirs:
        message = f"no project directory name contains {slug_contains}"
        raise TranscriptsUnavailableError(message)
    cutoff = since.timestamp()
    return sorted(f for d in dirs for f in d.glob("*.jsonl") if f.stat().st_mtime >= cutoff)


def is_eval_session(path: Path, branch_prefixes: list[str], cwd_patterns: list[str]) -> bool:
    """Whether a session ran in an eval sandbox, where a failure can be the designed result.

    The first record that names a working directory decides: its git branch
    starts with one of ``branch_prefixes``, or its directory matches one of
    ``cwd_patterns``. Backslashes in the directory become forward slashes first,
    so one pattern matches a Windows and a POSIX path alike.

    Returns:
        True for an eval session.
    """
    for record in iter_records(path):
        cwd = record.get("cwd")
        if isinstance(cwd, str):
            branch = str(record.get("gitBranch") or "")
            posix_cwd = cwd.replace("\\", "/")
            return branch.startswith(tuple(branch_prefixes)) or any(
                re.search(pattern, posix_cwd) for pattern in cwd_patterns
            )
    return False


def iter_records(path: Path) -> Iterator[JsonObject]:
    """Decoded JSON objects, one per line. Oversized or malformed lines are skipped.

    Yields:
        Each line that decodes to a JSON object.
    """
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


def _in_window(record: JsonObject, start: str, end: str) -> bool:
    stamp = record.get("timestamp")
    return isinstance(stamp, str) and start <= stamp < end


def _assistant_message(record: JsonObject) -> JsonObject:
    message = record.get("message")
    return message if record.get("type") == "assistant" and isinstance(message, dict) else {}


def _measured_tokens(path: Path, since: str) -> int | None:
    # None when no assistant usage row counts: a measured zero and no measurement differ.
    seen: set[str] = set()
    total = 0
    for record in iter_records(path):
        stamp = record.get("timestamp")
        if since and (not isinstance(stamp, str) or stamp < since):
            continue
        message = _assistant_message(record)
        usage = message.get("usage")
        message_id = message.get("id")
        if isinstance(usage, dict) and isinstance(message_id, str) and message_id not in seen:
            seen.add(message_id)
            total += sum(v for v in map(usage.get, _TOKEN_FIELDS) if isinstance(v, int))
    return total if seen else None


def session_tokens(path: Path, since: str = "") -> int:
    """Fresh tokens a session used: input, output, and cache write. Cache reads do not count.

    A transcript repeats one assistant message's usage on every content block,
    so each message id counts once. With ``since``, only records at or after
    that ISO timestamp count.

    Returns:
        The token total across the counted records, 0 when none count.
    """
    return _measured_tokens(path, since) or 0


def run_tokens(session_file: Path, since: str = "") -> int | None:
    """Tokens of one run: the session transcript plus its subagent transcripts.

    Returns:
        The session total plus the total of each subagent transcript, or None
        when no assistant usage row at or after ``since`` exists in any of them.
        None means unmeasured, which differs from a measured zero.
    """
    subagents = session_file.with_suffix("") / "subagents"
    files = [session_file]
    if subagents.is_dir():
        files += sorted(subagents.glob("*.jsonl"))
    parts = [tokens for f in files if (tokens := _measured_tokens(f, since)) is not None]
    return sum(parts) if parts else None


def _is_noise(tool: str, error: str, command: str | None, first_line: str) -> bool:
    shell_noise = tool in SHELL_TOOLS and command and is_self_inflicted(command, error)
    return bool(shell_noise or _SANDBOX_EXIT_LINE.match(first_line))


def failure_key(tool: str, error: str, command: str | None) -> str | None:
    """The fingerprint of a failure worth counting, or None for noise.

    A shell failure's first line is often only ``Exit code N``; the cause sits
    below it. A script that prints a ``KEY: value`` report names the cause on a
    ``STOP:`` or ``ERROR:`` line, so that line wins when present. Noise returns
    None: self-inflicted shell failures (the agent's own scratch code, verdict
    lines) and inline programs that a sandbox runner ran and that exited nonzero.

    Returns:
        The fingerprint, or None when the failure is noise.
    """
    lines = [line for line in error.splitlines() if line.strip()]
    if _is_noise(tool, error, command, lines[0] if lines else ""):
        return None
    while lines and _EXIT_LINE.match(lines[0]):
        lines.pop(0)
    cause = next((line for line in lines if _CAUSE_LINE.match(line)), None)
    # Redact the raw line first: the fingerprint lowercases it, and the AWS key and JWT
    # rules in the classifier are case sensitive.
    first = cause or (lines[0] if lines else "")
    return failure_fingerprint(tool, redact_text(first))


class _Cluster:
    """The failed tool calls that share one fingerprint."""

    def __init__(self) -> None:
        self.occurrences = 0
        self.denials = 0
        self.sessions: set[str] = set()
        self.threads: set[str] = set()
        self.first = ""
        self.last = ""


def _failures(records: list[JsonObject]) -> Iterator[tuple[str, FailureEvent]]:
    for event in events_from_records(records):
        key = None if event.ok else failure_key(event.tool, event.error, event.input)
        if key is not None:
            yield key, event


def _last_stamp(path: Path) -> str:
    stamps = (r.get("timestamp") for r in iter_records(path))
    return max((s for s in stamps if isinstance(s, str)), default="")


def _drop_repeated_results(records: list[JsonObject], seen: set[str]) -> list[JsonObject]:
    """The records without the tool results an earlier file already showed.

    A resumed session starts a new file that repeats the history it continues.
    The ``tool_use_id`` is the only id a repeat keeps: record uuids change.
    Every result id in ``records`` is added to ``seen``.

    Returns:
        The records in order. One that repeats a result loses only that block.
    """
    kept: list[JsonObject] = []
    found: set[str] = set()
    for record in records:
        message = record.get("message")
        if record.get("type") != "user" or not isinstance(message, dict):
            kept.append(record)
            continue
        content = message.get("content")
        if not isinstance(content, list):
            kept.append(record)
            continue
        ids = [b.get("tool_use_id") if isinstance(b, dict) else None for b in content]
        found.update(i for i in ids if isinstance(i, str))
        blocks = [b for b, i in zip(content, ids, strict=True) if i not in seen]
        kept.append({**record, "message": {**message, "content": blocks}})
    seen |= found
    return kept


def _add_session(
    clusters: dict[str, _Cluster],
    path: Path,
    records: list[JsonObject],
    paired_records: list[JsonObject],
) -> None:
    stamps = [str(r["timestamp"]) for r in records]
    thread = _THREAD_RE.search(path.parent.name)
    for key, event in _failures(paired_records):
        cluster = clusters.setdefault(key, _Cluster())
        cluster.occurrences += 1
        cluster.denials += int(is_denial(event.error))
        cluster.sessions.add(path.stem)
        if thread:
            cluster.threads.add(thread.group(1))
        cluster.first = min(cluster.first or stamps[0], *stamps)
        cluster.last = max(cluster.last, *stamps)


def _cluster_finding(key: str, cluster: _Cluster, total_sessions: int) -> Finding:
    tool, _, line = key.partition("|")
    line = redact_text(line)
    denial = cluster.denials * 2 >= cluster.occurrences
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    if denial:
        advice = (
            "Most hits are permission or policy denials: "
            "agents keep trying an action a rule blocks, "
            "so the instruction that leads them there is missing or unclear."
        )
    else:
        advice = (
            "Each new run pays for the same failure again: "
            "no skill, script, or rule "
            "carries the fix forward."
        )
    return Finding(
        key=f"transcripts:tool-failure:{digest}",
        friction_class="agent-requirements" if denial else "agent-tool",
        title=f"{tool} fails with `{line[:90]}` across {len(cluster.sessions)} sessions",
        source="transcripts",
        cost=Cost(unit="failed_tool_calls", value=cluster.occurrences),
        root_cause=(
            f"The normalized failure `{tool}|{line}` recurs in "
            f"{len(cluster.sessions)} sessions "
            f"from {len(cluster.threads)} T3 threads. {advice}"
        ),
        fix_detail=tool,
        counts={
            "failed_runs": len(cluster.sessions),
            "total_runs": total_sessions,
            "failed_tool_calls": cluster.occurrences,
            "sessions": len(cluster.sessions),
            "t3_threads": len(cluster.threads),
            "denials": cluster.denials,
        },
        first_seen=cluster.first[:19] + "Z",
        last_seen=cluster.last[:19] + "Z",
        ids=sorted(f"thread:{t}" for t in cluster.threads)[:10] + sorted(cluster.sessions)[:10],
        search_terms=[line[:60]],
    )


def tool_failure_findings(
    files: list[Path], start: str, end: str, min_sessions: int, min_occurrences: int
) -> tuple[list[Finding], int]:
    """Group failed tool calls by fingerprint across sessions.

    ``start`` and ``end`` are ISO timestamps. A failure belongs to the window by
    its result record, so a call made before ``start`` still pairs with a failing
    result inside the window. Every assistant record in the file feeds the pairing;
    only results inside the window can emit a failure.

    A failed call counts once, for the session that made it. Files are read in
    the order their last records were written, so an original comes before the
    resumed sessions that repeat it.

    A finding's run rate is the sessions that made the failing call over the
    sessions that had records in the window.

    Returns:
        The findings, most costly first, and the number of sessions that had
        records in the window.
    """
    clusters: dict[str, _Cluster] = {}
    sessions_read = 0
    seen: set[str] = set()
    for path in sorted(files, key=lambda f: (_last_stamp(f), f)):
        everything = _drop_repeated_results(list(iter_records(path)), seen)
        records = [r for r in everything if _in_window(r, start, end)]
        if records:
            sessions_read += 1
            paired = [
                r for r in everything if r.get("type") == "assistant" or _in_window(r, start, end)
            ]
            _add_session(clusters, path, records, paired)
    findings = [
        _cluster_finding(key, cluster, sessions_read)
        for key, cluster in clusters.items()
        if len(cluster.sessions) >= min_sessions and cluster.occurrences >= min_occurrences
    ]
    findings.sort(key=lambda f: f.cost.value, reverse=True)
    return findings, sessions_read
