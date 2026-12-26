"""Read session transcripts into per-subject tallies. Read-only."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from scripts.failure_classifier import is_denial
from scripts.forge.measure import SessionTally
from scripts.forge.schema import ForgeError, Subject
from scripts.friction_judge.transcripts import is_eval_session, iter_records

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from scripts.forge.schema import Window
    from scripts.friction_judge.schema import JsonObject, TranscriptSettings

Tallies = dict[Subject, dict[str, SessionTally]]

_FRESH_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens")
_MCP_RE = re.compile(r"^mcp__(.+?)__.+$")
# Profiles are public, and an operator can run private tools. Only a tool that
# Claude Code ships, or an MCP server that this repository already names, keeps
# its name. Every other tool is counted under a fixed label.
PUBLIC_TOOLS = frozenset(
    {
        "Agent",
        "AskUserQuestion",
        "Bash",
        "Edit",
        "Glob",
        "Grep",
        "NotebookEdit",
        "Read",
        "SendMessage",
        "Skill",
        "Task",
        "TaskStop",
        "TodoWrite",
        "ToolSearch",
        "WebFetch",
        "WebSearch",
        "Write",
    }
)
PUBLIC_MCP_SERVERS = frozenset(
    {
        "deepwiki",
        "github",
        "hindsight",
        "plugin_context-mode_context-mode",
        "serena",
        "t3-code",
    }
)
# A closed list. The error text itself never leaves this module: profiles are
# committed to a public repository.
_FAILURE_MODES = (
    ("timeout", re.compile(r"timed? ?out", re.IGNORECASE)),
    ("missing_path", re.compile(r"no such file|does not exist|not found", re.IGNORECASE)),
    ("nonzero_exit", re.compile(r"\bexit(?: code)? [1-9]\d*", re.IGNORECASE)),
)
# A gateway alias or a cloud resource name can also stand in the model field.
_PUBLIC_MODEL_RE = re.compile(
    r"^(?:claude-(?:opus|sonnet|haiku|fable)-\d+(?:-\d{1,2})?|gpt-\d+(?:\.\d+)?(?:-[a-z]+)?)$"
)


def session_ref(session: str) -> str:
    """The public form of a session id. The holder of the store can match it.

    Returns:
        A shortened SHA-256, so the id itself is not published.
    """
    return "sha256:" + hashlib.sha256(session.encode()).hexdigest()[:20]


def transcript_paths(root: Path, slug_contains: list[str], window: Window) -> list[Path]:
    """Session and subagent transcripts of the matching projects.

    Returns:
        Files changed on or after the window start, sorted by path.

    Raises:
        ForgeError: No project directory matches.
    """
    projects = root / "projects"
    dirs = (
        [d for d in projects.iterdir() if d.is_dir() and any(s in d.name for s in slug_contains)]
        if projects.is_dir()
        else []
    )
    if not dirs:
        message = f"no transcript project matches {slug_contains}"
        raise ForgeError(message)
    cutoff = datetime.fromisoformat(window.start).replace(tzinfo=UTC).timestamp()
    return sorted(p for d in dirs for p in d.rglob("*.jsonl") if p.stat().st_mtime >= cutoff)


def tool_name(name: str) -> str:
    """The public label of a tool. Each MCP tool folds into its server.

    Returns:
        The tool name, ``mcp__<server>``, or ``mcp__other`` or ``other`` for a
        name that is not public.
    """
    match = _MCP_RE.match(name)
    if match:
        server = match.group(1)
        return f"mcp__{server}" if server in PUBLIC_MCP_SERVERS else "mcp__other"
    return name if name in PUBLIC_TOOLS else "other"


def model_label(model: str) -> str:
    """The public label of a model id.

    Returns:
        The id when it is a published Claude or GPT id, else ``other``.
    """
    return model if _PUBLIC_MODEL_RE.match(model) else "other"


def failure_mode(error: str) -> str:
    """Put a failed tool call in one class of a closed list.

    Returns:
        ``denied``, ``timeout``, ``missing_path``, ``nonzero_exit``, or ``other``.
    """
    if is_denial(error):
        return "denied"
    return next((mode for mode, pattern in _FAILURE_MODES if pattern.search(error)), "other")


def _subjects(record: JsonObject, message: JsonObject) -> list[Subject]:
    # Each value is external text that can become a path, so a value that is not
    # a plain id (``plugin:skill``, for one) has no profile.
    model, effort = str(message.get("model") or ""), str(record.get("effort") or "")
    raw = [
        ("model", model, effort),
        ("skill", str(record.get("attributionSkill") or ""), ""),
        ("agent", str(record.get("attributionAgent") or ""), ""),
    ]
    subjects = []
    for kind, name, level in raw:
        try:
            subjects.append(Subject.parse(kind, name, level))
        except ForgeError:
            continue
    return subjects


def _blocks(message: JsonObject, kind: str) -> Iterator[JsonObject]:
    content = message.get("content")
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == kind:
            yield block


def _text(content: object) -> str:
    return content if isinstance(content, str) else json.dumps(content)


class _FileReader:
    """Adds one transcript file to the tallies."""

    def __init__(self, tallies: Tallies, window: Window) -> None:
        self.tallies = tallies
        self.window = window
        # Tool use id to the tallies that own the call.
        self.uses: dict[str, list[SessionTally]] = {}

    def _in_window(self, record: JsonObject) -> bool:
        # A resumed session copies the history it continues. The copy names its
        # source in ``forkedFrom``, and the source file holds the original.
        stamp = record.get("timestamp")
        return (
            "forkedFrom" not in record
            and isinstance(stamp, str)
            and self.window.start <= stamp < self.window.end
        )

    def _tally(self, subject: Subject, session: str, stamp: str) -> SessionTally:
        tally = self.tallies.setdefault(subject, {}).setdefault(
            session, SessionTally(session=session, first=stamp)
        )
        tally.first = min(tally.first, stamp)
        return tally

    def _assistant(self, record: JsonObject, message: JsonObject) -> None:
        session, stamp = str(record.get("sessionId") or ""), str(record["timestamp"])
        if not session or message.get("model") == "<synthetic>":
            return
        usage = message.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        counts = [v if isinstance(v := usage.get(f), int) else 0 for f in _FRESH_FIELDS]
        complete = bool(message.get("model") and record.get("effort") and "output_tokens" in usage)
        request = str(record.get("requestId") or message.get("id") or record.get("uuid"))
        owners = [self._tally(s, session, stamp) for s in _subjects(record, message)]
        for tally in owners:
            tally.records += 1
            tally.complete += complete
            if request not in tally.requests:
                tally.models[model_label(str(message.get("model") or ""))] += 1
            tally.add_request(request, counts[1], sum(counts))
        for block in _blocks(message, "tool_use"):
            self.uses[str(block.get("id"))] = owners
            for tally in owners:
                tally.tools[tool_name(str(block.get("name")))] += 1

    def _results(self, message: JsonObject) -> None:
        for block in _blocks(message, "tool_result"):
            for tally in self.uses.pop(str(block.get("tool_use_id")), []):
                tally.tool_results += 1
                if block.get("is_error") is True:
                    tally.failure_modes[failure_mode(_text(block.get("content")))] += 1

    def read(self, records: Iterable[JsonObject]) -> set[str]:
        """Add every record of the window.

        Returns:
            The sessions that linked a pull request.
        """
        linked: set[str] = set()
        for record in records:
            if not self._in_window(record):
                continue
            if record.get("type") == "pr-link":
                linked.add(str(record.get("sessionId")))
            message = record.get("message")
            if not isinstance(message, dict):
                continue
            if record.get("type") == "assistant":
                self._assistant(record, message)
            elif record.get("type") == "user":
                self._results(message)
        return linked


def collect(paths: Iterable[Path], window: Window, settings: TranscriptSettings) -> Tallies:
    """Tally every subject seen in the window. Eval sessions are left out.

    Returns:
        Subject to session id to tally.
    """
    tallies: Tallies = {}
    linked: set[str] = set()
    for path in paths:
        if is_eval_session(
            path, settings["exclude_branch_prefixes"], settings["exclude_cwd_patterns"]
        ):
            continue
        linked |= _FileReader(tallies, window).read(iter_records(path))
    for sessions in tallies.values():
        for tally in sessions.values():
            tally.pr_linked = tally.session in linked
    return tallies


def top_subjects(tallies: Tallies, kind: str, catalog: set[str], limit: int) -> list[Subject]:
    """The subjects of one kind with the most sessions.

    Only names in ``catalog`` count. A session can also use a private skill of
    the operator, and that name does not belong in this repository.

    Returns:
        At most ``limit`` subjects, most sessions first.
    """
    known = [s for s in tallies if s.kind == kind and s.name in catalog]
    return sorted(known, key=lambda s: (-len(tallies[s]), s.name))[:limit]
