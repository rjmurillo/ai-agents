"""Result-line protocol shared by the pipeline-validator driver scripts (ADR-127 decision 4).

A script builds a ``Result``, then ``emit`` prints it in one of two formats:

* ``human``: ``KEY: value`` lines, then one terminal ``NEXT: <act>`` or
  ``STOP: <reason> [detail]`` line. No color codes.
* ``json``: the ADR-103 envelope. ``Data`` holds the same keys, and
  ``Error.Code`` equals the exit code.

Every value is cleaned before it is stored: control characters and Unicode
line breaks become spaces, URL userinfo is dropped, and the value is cut to
``MAX_VALUE_CHARS``. A value from a remote, a PR, or an API cannot forge a
control line or leak a credential.

Stdout stays within 60 lines and 32,000 bytes. Overflow goes to an owner-only
file in the scratch directory, whose path prints as ``DETAIL_FILE``.

Stdlib only, Python 3.10 floor: the locator runs this under a bare
``python3 -I`` (ADR-121). This skill installs without ``ship``, so it carries
its own protocol module instead of loading ship's.
"""

from __future__ import annotations

import json
import os
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

KEY_RE = re.compile(r"[A-Z][A-Z0-9_]*")
TOKEN_RE = re.compile(r"[a-z][a-z0-9-]*")
MAX_LINES = 60
MAX_BYTES = 32000
MAX_VALUE_CHARS = 500
MAX_LOG_LINE_CHARS = 2000
# Room kept under the byte cap for the DETAIL_FILE line and the envelope.
_TAIL_RESERVE = 1024
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
# The rest of a URL token. It ends at ASCII whitespace only, so a password that
# holds another space character stays in one token. No backtracking: linear.
_URL_TAIL_RE = re.compile(r"://([^ \t\r\n\f\v]*)")
OUTPUT_FORMATS = ("json", "human", "auto")
ERROR_TYPES = {1: "VerificationFailed", 2: "InvalidParams", 3: "ApiError", 4: "AuthError"}
VERSION = "1.0.0"
SCRATCH_PARTS = (".project-toolkit", "scratch")


def clean(value: object, limit: int = MAX_VALUE_CHARS) -> str:
    """Return ``value`` as one safe line: no control characters, no URL userinfo.

    A URL loses everything up to its last ``@``, so a password that holds an
    ``@`` or a ``/`` goes too.
    """
    text = _URL_TAIL_RE.sub(lambda url: "://" + url[1].rpartition("@")[2], str(value))
    text = " ".join(_CONTROL_RE.sub(" ", text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


@dataclass
class Result:
    """Result lines plus exactly one terminal line and its exit code."""

    script: str
    reasons: frozenset[str]
    lines: list[tuple[str, str]] = field(default_factory=list)
    terminal: tuple[str, str] | None = None
    exit_code: int = 0
    root: Path | None = None

    def add(self, key: str, value: object) -> None:
        if not KEY_RE.fullmatch(key) or key in {"NEXT", "STOP"}:
            raise ValueError(f"invalid result key: {key!r}")
        self.lines.append((key, clean(value)))

    def next(self, act: str) -> Result:
        if not TOKEN_RE.fullmatch(act):
            raise ValueError(f"invalid next act: {act!r}")
        return self._end(("NEXT", act), 0)

    def stop(self, reason: str, code: int, detail: str = "") -> Result:
        if reason not in self.reasons:
            raise ValueError(f"undeclared stop reason: {reason!r}")
        if code not in ERROR_TYPES:
            raise ValueError(f"stop exit code must be 1 to 4, got {code}")
        return self._end(("STOP", f"{reason} {clean(detail)}".rstrip()), code)

    def _end(self, terminal: tuple[str, str], code: int) -> Result:
        if self.terminal is not None:
            raise ValueError("terminal line already set")
        self.terminal = terminal
        self.exit_code = code
        return self


def scratch_dir(root: Path) -> Path | None:
    """Return the scratch directory under ``root``, created, or None when it is unsafe.

    A symlinked component could send the file anywhere on disk, so it is
    refused, never followed.
    """
    current = root
    try:
        for part in SCRATCH_PARTS:
            current = current / part
            if current.is_symlink():
                return None
            current.mkdir(mode=0o700, exist_ok=True)
    except OSError:
        return None
    return current


def write_detail(name: str, text: str, root: Path | None) -> str:
    """Write ``text``, each line cleaned, to a new owner-only scratch file.

    Return its path relative to ``root``, or ``unavailable``.
    """
    directory = scratch_dir(root) if root is not None else None
    if directory is None or root is None:
        return "unavailable"
    lines = text.removesuffix("\n").split("\n")
    path = directory / f"{name}-{uuid.uuid4().hex}.txt"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as handle:
            handle.writelines(clean(line, MAX_LOG_LINE_CHARS) + "\n" for line in lines)
    except OSError:
        return "unavailable"
    return path.relative_to(root).as_posix()


def _cost(line: str) -> int:
    """Bytes a line costs in the larger format: JSON escapes quotes and backslashes."""
    return len(json.dumps(line).encode("utf-8")) + 1


def _fit(result: Result, terminal: tuple[str, str]) -> list[tuple[str, str]]:
    """Return the lines that fit both caps, spilling the full set to a detail file."""
    body = [f"{key}: {value}" for key, value in result.lines]
    # JSON prints a STOP twice: once in Data and once in Error.
    budget = MAX_BYTES - _TAIL_RESERVE - 2 * _cost(": ".join(terminal))
    kept = 0
    used = 0
    for line in body:
        used += _cost(line)
        if used > budget:
            break
        kept += 1
    if kept == len(body) and kept < MAX_LINES:
        return list(result.lines)
    path = write_detail(result.script.removesuffix(".py"), "\n".join(body) + "\n", result.root)
    return [*result.lines[: min(kept, MAX_LINES - 2)], ("DETAIL_FILE", path)]


def _envelope(result: Result, terminal: tuple[str, str], lines: list[tuple[str, str]]) -> str:
    data: dict[str, str | list[str]] = {}
    for key, value in lines:
        seen = data.get(key)
        if seen is None:
            data[key] = value
        else:
            data[key] = [*seen, value] if isinstance(seen, list) else [seen, value]
    data[terminal[0]] = terminal[1]
    error = None
    if result.exit_code:
        error = {
            "Message": terminal[1],
            "Code": result.exit_code,
            "Type": ERROR_TYPES[result.exit_code],
        }
    envelope = {
        "Success": not result.exit_code,
        "Data": data,
        "Error": error,
        "Metadata": {
            "Script": result.script,
            "Version": VERSION,
            "Timestamp": datetime.now(timezone.utc).isoformat(),
        },
    }
    return json.dumps(envelope, separators=(",", ":"))


def resolve_format(requested: str) -> str:
    """Resolve ``auto`` per ADR-103: json when stdout is captured, else human."""
    if requested in {"json", "human"}:
        return requested
    return "human" if sys.stdout.isatty() else "json"


def render(result: Result, output_format: str) -> str:
    """Return the stdout text for ``result`` in the resolved format."""
    terminal = result.terminal
    if terminal is None:
        raise ValueError("result has no terminal line")
    lines = _fit(result, terminal)
    if resolve_format(output_format) == "json":
        return _envelope(result, terminal, lines) + "\n"
    return "".join(f"{key}: {value}\n" for key, value in [*lines, terminal])


def emit(result: Result, output_format: str) -> int:
    """Print ``result`` and return its exit code.

    ``python3 -I`` ignores PYTHONIOENCODING, so a character outside a Windows
    code page is replaced, never raised, and the terminal line always prints.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")
    sys.stdout.write(render(result, output_format))
    sys.stdout.flush()
    return result.exit_code
