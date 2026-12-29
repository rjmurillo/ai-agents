"""Full-text corpus export for skill-doctor.

``--export-corpus <path>`` writes one JSON object per user or assistant message,
with no truncation and no head/tail buffer, so another tool can read the whole
text. The seam is the file format, documented in panning-for-gold's
``references/corpus-format.md``. Nothing here imports that skill.

Capture is opt-in. ``SessionState.append`` records full text only while a
``CorpusCapture`` is active, so normal collection output is unchanged.

Copyright (c) 2026 Denver Technologies, Inc. MIT license, see ../LICENSE.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, TextIO

CORPUS_ROLES = frozenset({"user", "assistant"})
SKILL_ROOT = Path(__file__).resolve().parents[1]
REDACTION = "[REDACTED]"
OUTPUT_FILES = frozenset({"inventory.json", "audit_manifest.json"})
LONE_SURROGATE = re.compile("[\ud800-\udfff]")

# Token shapes that must not reach a corpus file: OpenAI-style keys, GitHub tokens,
# AWS access key ids, JWTs, Slack tokens, and bearer or token auth headers.
SECRET = re.compile(
    r"(?:(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}|gh[pour]_[A-Za-z0-9]{20,}"
    r"|ghs_[A-Za-z0-9._-]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|xox[abps]-[A-Za-z0-9-]{10,}|(?i:bearer\s+|authorization:\s*token\s+)[A-Za-z0-9._~+/=-]{20,})"
)


def redact(text: str) -> str:
    return SECRET.sub(REDACTION, text)


def _iso_timestamp(ts: Any) -> Any:
    """Return an ISO 8601 string for a datetime or epoch number, else `ts` unchanged.

    The corpus `ts` field is an ISO string or empty. An epoch number that does
    not convert becomes None, so the exporter falls back to the session start.
    """
    if hasattr(ts, "isoformat"):
        return ts.isoformat()
    if isinstance(ts, (int, float)):
        # Imported late: session_common imports this module at load time.
        from session_common import parse_session_timestamp

        parsed = parse_session_timestamp(ts)
        return None if parsed is None else parsed.isoformat()
    return ts


class CorpusCapture:
    """Hold the full-text messages of the session being parsed."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.line: Any = 0

    def begin(self) -> None:
        """Start a new session. Every parser builds one SessionState per session."""
        self.rows = []
        self.line = 0

    def record(self, role: str, text: str, ts: Any) -> None:
        self.record_at(self.line or len(self.rows) + 1, role, text, ts)

    def record_at(self, line: Any, role: str, text: str, ts: Any) -> None:
        if role not in CORPUS_ROLES or not text.strip():
            return
        ts = _iso_timestamp(ts)
        self.rows.append({"role": role, "text": text, "ts": ts, "line": line})


_CAPTURE: ContextVar[CorpusCapture | None] = ContextVar("corpus_capture", default=None)


def current_capture() -> CorpusCapture | None:
    return _CAPTURE.get()


class CorpusExporter:
    """Stream redacted corpus rows to one JSONL file."""

    def __init__(self, stream: TextIO, capture: CorpusCapture, target: Path) -> None:
        self._stream, self._capture = stream, capture
        self.target = target
        self.rows_written = 0

    def write_session(self, harness: str, meta: Any, file: str) -> None:
        fallback = _iso_timestamp(meta.get("started_at"))
        if not isinstance(fallback, str):
            fallback = ""
        for row in self._capture.rows:
            record = {
                "source": harness,
                "session": meta.get("id"),
                "path": file,
                "line": row["line"],
                "ts": row["ts"] or fallback,
                "role": row["role"],
                "text": redact(row["text"]),
            }
            line = json.dumps(record, ensure_ascii=False)
            # A lone surrogate cannot encode as UTF-8 and would discard the whole corpus.
            self._stream.write(LONE_SURROGATE.sub("\ufffd", line) + "\n")
            self.rows_written += 1


def _refuse(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def _checked_target(raw: str) -> Path:
    target = Path(raw).expanduser().resolve()
    if target.is_relative_to(SKILL_ROOT.resolve()):
        _refuse(f"--export-corpus must not write inside the skill directory: {target}")
    if target.is_dir():
        _refuse(f"--export-corpus needs a file path, got a directory: {target}")
    return target


def refuse_output_collision(raw: str, out: Path) -> None:
    """Refuse an export path that names a file the collector writes under `out`."""
    target = Path(raw).expanduser().resolve()
    root = out.expanduser().resolve()
    reserved = {(root / name).resolve() for name in OUTPUT_FILES}
    if target in reserved or (target.parent == root and target.name in OUTPUT_FILES):
        _refuse(f"--export-corpus names a report file under --out: {target}")
    if target.is_relative_to((root / "transcripts").resolve()):
        _refuse(f"--export-corpus must not write inside the transcripts directory: {target}")


def refuse_transcript_collision(path: Path, corpus: Path | None) -> None:
    """Refuse a transcript destination that is, or links to, the corpus file."""
    if corpus is None:
        return
    same = path.resolve() == corpus.resolve()
    if not same:
        try:
            same = os.path.samefile(path, corpus)
        except OSError:
            same = False
    if same:
        _refuse(f"sampled transcript {path} links to the --export-corpus file: {corpus}")


@contextmanager
def corpus_export(args: Any) -> Iterator[CorpusExporter | None]:
    """Yield an exporter while capture is active, or None when the flag is absent."""
    corpus_only = getattr(args, "harness", "auto") in ("t3", "gemini")
    if not args.export_corpus:
        if corpus_only:
            _refuse(f"--harness {args.harness} needs --export-corpus")
        yield None
        return
    target = _checked_target(args.export_corpus)
    stream, parent_fd = _open_export_stream(target)
    capture = CorpusCapture()
    token = _CAPTURE.set(capture)
    try:
        with stream:
            yield CorpusExporter(stream, capture, target)
    except BaseException:
        discard_partial(target, parent_fd)
        raise
    finally:
        _CAPTURE.reset(token)
        _close_fd(parent_fd)


def _dir_fd_supported() -> bool:
    """True when this platform can open and unlink a file relative to a directory fd."""
    return (
        os.open in os.supports_dir_fd
        and os.unlink in os.supports_dir_fd
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
    )


def _close_fd(fd: int | None) -> None:
    if fd is not None:
        os.close(fd)


def _open_export_stream(target: Path) -> tuple[TextIO, int | None]:
    """Create `target` exclusively and return its stream and a pinned parent directory fd.

    The parent fd pins the directory inode, so `discard_partial` removes the file
    from the directory this run created it in even if an ancestor path is swapped
    for a symlink mid-run (CWE-363). Where dir_fd is unsupported (Windows) the fd
    is None and the path-based create and unlink apply.
    """
    parent_fd: int | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if _dir_fd_supported():
            parent_fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            fd = os.open(target.name, flags | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
        else:
            fd = os.open(target, flags, 0o600)
        return os.fdopen(fd, "w", encoding="utf-8", newline="\n"), parent_fd
    except FileExistsError:
        _close_fd(parent_fd)
        _refuse(f"--export-corpus refuses to overwrite an existing file: {target}")
    except OSError as exc:
        _close_fd(parent_fd)
        _refuse(f"cannot write --export-corpus {target}: {exc}")
    raise AssertionError("unreachable: _refuse exits")  # pragma: no cover


def discard_partial(target: Path, parent_fd: int | None = None) -> None:
    """Remove a corpus file this run created, so a failed run does not block the next.

    With a `parent_fd`, the unlink is relative to that directory fd, not the path.
    """
    try:
        if parent_fd is None:
            target.unlink()
        else:
            os.unlink(target.name, dir_fd=parent_fd)
    except OSError:
        pass
