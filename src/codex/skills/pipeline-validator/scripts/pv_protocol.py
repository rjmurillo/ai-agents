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
import time
import uuid
from itertools import accumulate
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from pathlib import Path

# What json.loads can return.
JsonValue = dict[str, "JsonValue"] | list["JsonValue"] | str | int | float | bool | None
Json = dict[str, JsonValue]

KEY_RE = re.compile(r"[A-Z][A-Z0-9_]*")
TOKEN_RE = re.compile(r"[a-z][a-z0-9-]*")
MAX_LINES = 60
MAX_BYTES = 32000
MAX_VALUE_CHARS = 500
MAX_LOG_LINE_CHARS = 2000
# Room kept under the byte cap for the DETAIL_FILE line and the envelope.
TAIL_RESERVE = 1024
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
# The rest of a URL token. It ends at ASCII whitespace only, so a password that
# holds another space character stays in one token. No backtracking: linear.
URL_TAIL_RE = re.compile(r"://([^ \t\r\n\f\v]*)")
# JSON may write "/", ":", and "@" as an escape, and JSON inside JSON adds more
# backslashes. The match starts only at the first one, so a long run stays linear.
ESCAPE_RE = re.compile(r"(?<!\\)\\+(?:/|u00(2f|3a|40))", re.IGNORECASE)
# A host without userinfo: a dotted name, localhost, or an IPv6 address, then a port.
# Only the path, the query, or the end of the token closes it. Any other character,
# such as a quote or a comma, may belong to a user name or a password.
PLAIN_HOST_RE = re.compile(
    r"(?:localhost|\[[0-9A-Fa-f:.]+\]|(?:[A-Za-z0-9-]+\.)+[A-Za-z0-9-]+)(?::[0-9]{1,5})?"
    r"(?:[/?#]|\"?$)"
)
OUTPUT_FORMATS = ("json", "human", "auto")
ERROR_TYPES = {1: "VerificationFailed", 2: "InvalidParams", 3: "ApiError", 4: "AuthError"}
VERSION = "1.0.0"
SCRATCH_PARTS = (".project-toolkit", "scratch")


def without_userinfo(url: re.Match[str]) -> str:
    """Drop the userinfo of a URL, and keep an ``@`` in its path (a feed view, a scope).

    Any other URL loses everything up to its last ``@``, so a password that holds an
    ``@`` or a ``/`` goes too. The cut can also drop harmless text: a host without a dot,
    or the rest of minified JSON after a URL without a path. That is the safe direction.
    A dotted user name with a password such as ``12/x`` stays: by the URL syntax, that is
    a host, a port, and a path.

    Returns:
        The URL from ``://`` on.
    """
    # One token can hold more than one URL, for example in minified JSON.
    parts = url[1].split("://")
    first = next((i for i, part in enumerate(parts) if not PLAIN_HOST_RE.match(part)), len(parts))
    kept = "".join("://" + part for part in parts[:first])
    rest = "://".join(parts[first:]).rpartition("@")[2]
    return f"{kept}://{rest}" if first < len(parts) else kept


def clean(value: JsonValue | Path, limit: int = MAX_VALUE_CHARS) -> str:
    """Make ``value`` one safe line: no control characters, no URL userinfo.

    Returns:
        The line, cut to ``limit`` characters.
    """
    text = ESCAPE_RE.sub(lambda m: chr(int(m[1], 16)) if m[1] else "/", str(value))
    text = URL_TAIL_RE.sub(without_userinfo, text)
    text = " ".join(CONTROL_RE.sub(" ", text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Result(NamedTuple):
    """Result lines plus exactly one terminal line and its exit code."""

    script: str
    reasons: frozenset[str]
    lines: list[tuple[str, str]]
    root: Path | None = None
    terminal: tuple[str, str] | None = None
    exit_code: int = 0

    def add(self, key: str, value: JsonValue) -> None:
        """Store one cleaned ``KEY: value`` line.

        Raises:
            ValueError: ``key`` is not a result key.
        """
        if not KEY_RE.fullmatch(key) or key in {"NEXT", "STOP"}:
            message = f"invalid result key: {key!r}"
            raise ValueError(message)
        self.lines.append((key, clean(value)))

    def next(self, act: str) -> Result:
        """End on ``NEXT: <act>`` with exit code 0.

        Returns:
            The ended result.

        Raises:
            ValueError: ``act`` is not a token.
        """
        if not TOKEN_RE.fullmatch(act):
            message = f"invalid next act: {act!r}"
            raise ValueError(message)
        return self.end(("NEXT", act), 0)

    def stop(self, reason: str, code: int, detail: str = "") -> Result:
        """End on ``STOP: <reason> [detail]`` with exit code ``code``.

        Returns:
            The ended result.

        Raises:
            ValueError: The script does not declare ``reason``, or ``code`` is not 1 to 4.
        """
        if reason not in self.reasons or code not in ERROR_TYPES:
            message = f"undeclared stop: {reason!r} with exit code {code}"
            raise ValueError(message)
        return self.end(("STOP", f"{reason} {clean(detail)}".rstrip()), code)

    def end(self, terminal: tuple[str, str], code: int) -> Result:
        """Set the one terminal line.

        Returns:
            The ended result.

        Raises:
            ValueError: The result already ended.
        """
        if self.terminal:
            message = "terminal line already set"
            raise ValueError(message)
        return self._replace(terminal=terminal, exit_code=code)


def scratch_dir(root: Path) -> Path | None:
    """Create the scratch directory under ``root``.

    A symlinked component could send the file anywhere on disk, so it is
    refused, never followed.

    Returns:
        The directory, or None when it is unsafe or cannot be created.
    """
    current = root
    try:
        for part in SCRATCH_PARTS:
            current = current.joinpath(part)
            if current.is_symlink():
                return None
            current.mkdir(mode=0o700, exist_ok=True)
    except OSError:
        return None
    return current


def write_detail(name: str, text: str, root: Path | None) -> str:
    """Write ``text``, each line cleaned, to a new owner-only scratch file.

    Returns:
        Its path relative to ``root``, or ``unavailable``.
    """
    directory = scratch_dir(root) if root else None
    if not root or not directory:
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


def line_cost(line: str) -> int:
    """Count the bytes of a line in the larger format: JSON escapes quotes and backslashes.

    Returns:
        The byte count with its separator.
    """
    return len(json.dumps(line).encode("utf-8")) + 1


def fit(result: Result, terminal: tuple[str, str]) -> list[tuple[str, str]]:
    """Keep the lines that fit both caps, and spill the full set to a detail file.

    Returns:
        The lines to print before the terminal line.
    """
    body = [f"{key}: {value}" for key, value in result.lines]
    # JSON prints a STOP twice: once in Data and once in Error.
    budget = MAX_BYTES - TAIL_RESERVE - 2 * line_cost(": ".join(terminal))
    kept = sum(used <= budget for used in accumulate(map(line_cost, body)))
    if kept == len(body) and kept < MAX_LINES:
        return list(result.lines)
    path = write_detail(result.script.removesuffix(".py"), "\n".join(body) + "\n", result.root)
    return [*result.lines[: min(kept, MAX_LINES - 2)], ("DETAIL_FILE", path)]


def envelope(result: Result, terminal: tuple[str, str], lines: list[tuple[str, str]]) -> str:
    """Build the ADR-103 envelope. A key that repeats holds a list.

    Returns:
        The JSON text.
    """
    pairs = [*lines, terminal]
    grouped = {name: [value for key, value in pairs if key == name] for name, _ in pairs}
    error = {
        "Message": terminal[1],
        "Code": result.exit_code,
        "Type": ERROR_TYPES.get(result.exit_code),
    }
    return json.dumps(
        {
            "Success": not result.exit_code,
            "Data": {k: found if len(found) > 1 else found[0] for k, found in grouped.items()},
            "Error": error if result.exit_code else None,
            "Metadata": {
                "Script": result.script,
                "Version": VERSION,
                "Timestamp": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
            },
        },
        separators=(",", ":"),
    )


def resolve_format(requested: str) -> str:
    """Resolve ``auto`` per ADR-103: json when stdout is captured, else human.

    Returns:
        ``json`` or ``human``.
    """
    if requested in {"json", "human"}:
        return requested
    return "human" if sys.stdout.isatty() else "json"


def render(result: Result, output_format: str) -> str:
    """Build the stdout text for ``result``.

    Returns:
        The text in the resolved format.

    Raises:
        ValueError: The result has no terminal line.
    """
    terminal = result.terminal
    if not terminal:
        message = "result has no terminal line"
        raise ValueError(message)
    lines = fit(result, terminal)
    if resolve_format(output_format) == "json":
        return envelope(result, terminal, lines) + "\n"
    return "".join(f"{key}: {value}\n" for key, value in [*lines, terminal])


def emit(result: Result, output_format: str) -> int:
    """Print ``result``.

    ``python3 -I`` ignores PYTHONIOENCODING, so a character outside a Windows
    code page is replaced, never raised, and the terminal line always prints.

    Returns:
        The exit code of the result.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure:
        reconfigure(errors="replace")
    sys.stdout.write(render(result, output_format))
    sys.stdout.flush()
    return result.exit_code
