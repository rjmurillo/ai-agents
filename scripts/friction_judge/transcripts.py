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
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.failure_classifier import (
    SHELL_TOOLS,
    events_from_records,
    failure_fingerprint,
    is_denial,
    redact_text,
)
from scripts.failure_classifier.failure_noise import is_self_inflicted
from scripts.friction_judge.findings import TOOL_FAILURE_PREFIX, Cost, Finding

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping
    from datetime import datetime

    from scripts.failure_classifier.classifier import FailureEvent
    from scripts.friction_judge.schema import JsonObject

MAX_LINE_CHARS = 4 * 1024 * 1024
_EXIT_LINE = re.compile(r"^\s*exit code \d+\s*$", re.IGNORECASE)
# A sandbox runner (context-mode ctx_execute) reports the inline program's own exit first.
_SANDBOX_EXIT_LINE = re.compile(r"^\s*exit \d+ \u00b7 [\d.]+ ?[KMG]?B\s*$", re.IGNORECASE)
_CAUSE_LINE = re.compile(r"^\s*(?:STOP|ERROR|FATAL)\s*:", re.IGNORECASE)
_THREAD_RE = re.compile(r"-t3-([0-9a-f]{8})-")
_CAUSE_TEXT = re.compile(r"^The normalized failure `(.+)` recurs in \d+ sessions", re.MULTILINE)
_SLUG_UNSAFE = re.compile(r"[^A-Za-z0-9]")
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
    # ``iterdir`` fails on a directory that it cannot read. ``glob`` skips it, and the
    # sessions in it would silently leave the counts.
    files = [f for d in dirs for f in d.iterdir() if f.suffix == ".jsonl"]
    return sorted(f for f in files if f.stat().st_mtime >= cutoff)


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


def _own_in_window(record: JsonObject, start: str, end: str) -> bool:
    # A resumed session's file repeats the history it continues. Each repeated record
    # names its source in ``forkedFrom``; the source session's own file holds the original.
    return "forkedFrom" not in record and _in_window(record, start, end)


def _assistant_message(record: JsonObject) -> JsonObject:
    message = record.get("message")
    return message if record.get("type") == "assistant" and isinstance(message, dict) else {}


def _own_in_span(record: JsonObject, since: str, until: str) -> bool:
    # ``_own_in_window`` with optional bounds: an empty bound is open.
    stamp = record.get("timestamp")
    dated = isinstance(stamp, str) and since <= stamp and (not until or stamp < until)
    return "forkedFrom" not in record and (dated or not (since or until))


def _measured_tokens(path: Path, since: str, until: str = "") -> int | None:
    # None when no assistant usage row counts: a measured zero and no measurement differ.
    seen: set[str] = set()
    total = 0
    for record in iter_records(path):
        if not _own_in_span(record, since, until):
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


def run_tokens(session_file: Path, since: str = "", until: str = "") -> int | None:
    """Tokens of one run: the session transcript plus its subagent transcripts.

    With ``until``, only records before that ISO timestamp count.

    Returns:
        The session total plus the total of each subagent transcript, or None
        when no assistant usage row of its own in that span exists in any of them.
        None means unmeasured, which differs from a measured zero.
    """
    subagents = session_file.with_suffix("") / "subagents"
    files = [session_file]
    if subagents.is_dir():
        files += sorted(subagents.glob("*.jsonl"))
    parts = [tokens for f in files if (tokens := _measured_tokens(f, since, until)) is not None]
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


def finding_key(fingerprint: str) -> str:
    return TOOL_FAILURE_PREFIX + hashlib.sha256(fingerprint.encode()).hexdigest()[:12]


def _cluster_finding(key: str, cluster: _Cluster, total_sessions: int) -> Finding:
    tool, _, line = key.partition("|")
    line = redact_text(line)
    denial = bool(cluster.occurrences) and cluster.denials * 2 >= cluster.occurrences
    if not cluster.occurrences:
        advice = "No session in the count window shows it."
    elif denial:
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
        key=finding_key(key),
        friction_class="agent-requirements" if denial else "agent-tool",
        title=f"{tool} fails with `{line[:90]}` in many sessions",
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


def _paired(everything: list[JsonObject], start: str, end: str) -> list[JsonObject]:
    # Every assistant record feeds the pairing. Only a result in the window can be a failure.
    return [r for r in everything if r.get("type") == "assistant" or _own_in_window(r, start, end)]


def tool_failure_findings(
    files: list[Path], start: str, end: str, min_sessions: int, min_occurrences: int
) -> tuple[list[Finding], int]:
    """Group failed tool calls by fingerprint across sessions.

    ``start`` and ``end`` are ISO timestamps. A failure belongs to the window by
    its result record, so a call made before ``start`` still pairs with a failing
    result inside the window. Every assistant record in the file feeds the pairing;
    only results inside the window can emit a failure.

    A failed call counts once, for the session that recorded its result: a record a resumed
    session copied from an earlier one emits no failure and makes no run. When the
    earlier session's file is gone, its failures are not counted.

    A finding's run rate is the sessions that recorded the failing result over the
    sessions that had records of their own in the window.

    Returns:
        The findings, most costly first, and the number of sessions that had
        records of their own in the window.
    """
    clusters: dict[str, _Cluster] = {}
    sessions_read = 0
    for path in files:
        everything = list(iter_records(path))
        records = [r for r in everything if _own_in_window(r, start, end)]
        if records:
            sessions_read += 1
            _add_session(clusters, path, records, _paired(everything, start, end))
    findings = [
        _cluster_finding(key, cluster, sessions_read)
        for key, cluster in clusters.items()
        if len(cluster.sessions) >= min_sessions and cluster.occurrences >= min_occurrences
    ]
    findings.sort(key=lambda f: f.cost.value, reverse=True)
    return findings, sessions_read


def quiet_finding(
    key: str, body: str, total_sessions: int, window: tuple[str, str]
) -> Finding | None:
    """Build the finding of an open issue whose failure no session shows any more.

    The issue ``body`` names the failure, without the home directories that its key hashes.

    Returns:
        The finding with zero failures, or None when ``body`` does not name the failure.
    """
    named = _CAUSE_TEXT.search(body)
    if named is None:
        return None
    cluster = _Cluster()
    cluster.first, cluster.last = window
    finding = _cluster_finding(named[1], cluster, total_sessions)
    finding.key = key
    return finding


class SessionRun(NamedTuple):
    """One session with records of its own in a period."""

    session_id: str
    first_seen: str
    last_seen: str
    failed: bool


def failure_runs(
    files: Iterable[Path], key: str, start: str, end: str, *, worked: bool = False
) -> list[SessionRun]:
    """List the sessions of a period and mark those that show the failure ``key``.

    ``start`` and ``end`` are ISO timestamps, and the counting rules are those of
    ``tool_failure_findings``. With ``worked``, a session counts only when it shows the
    failure or holds a reply of the agent: any other session cannot test a fix.

    Returns:
        One row for each session, oldest first.
    """
    runs = []
    for path in files:
        everything = list(iter_records(path))
        records = [r for r in everything if _own_in_window(r, start, end)]
        if not records:
            continue
        clusters: dict[str, _Cluster] = {}
        _add_session(clusters, path, records, _paired(everything, start, end))
        failed = any(finding_key(fingerprint) == key for fingerprint in clusters)
        replied = any(_is_reply(r) for r in everything if _own_in_window(r, "", end))
        if failed or replied or not worked:
            stamps = [str(r["timestamp"]) for r in records]
            runs.append(SessionRun(path.stem, min(stamps), max(stamps), failed))
    return sorted(runs, key=lambda run: (run.first_seen, run.session_id))


def _is_reply(record: JsonObject) -> bool:
    # Claude Code also writes a failed API call as an assistant record.
    return record.get("type") == "assistant" and not record.get("isApiErrorMessage")


def started_before(path: Path, moment: str) -> bool:
    """Whether a session has a record of its own from before ``moment``.

    Returns:
        True when the session was already open at that time.
    """
    return any(_own_in_window(record, "", moment) for record in iter_records(path))


def scan_transcript(
    env: Mapping[str, str], cwd: Path, root_env: str, since: datetime | None = None
) -> Path | None:
    """This run's session transcript for ``cwd``, when it can be told apart from others.

    A host that keeps no transcripts (for example a container) has none. With
    ``since``, the transcript is the one file written at or after the cycle
    start. When two or more were, another session shares this checkout and
    its usage would be charged to this cycle, so none is returned. The cycle
    then records its scan cost as unmeasured instead of using a wrong one.

    Returns:
        The transcript path, or None.
    """
    root = env.get(root_env, "").strip() or str(Path.home() / ".claude")
    folder = Path(root) / "projects" / _SLUG_UNSAFE.sub("-", str(cwd))
    files = (
        sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    )
    if since is not None:
        files = [f for f in files if f.stat().st_mtime >= since.timestamp()]
        return files[0] if len(files) == 1 else None
    return files[-1] if files else None
