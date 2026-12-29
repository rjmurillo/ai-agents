"""Text parsing for ADR files: frontmatter, prose lines, status, and cited-path cleaning.

Stdlib only. Pure functions over lines and strings; no filesystem or git access.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

STATUS_HEADING = re.compile(r"^#{2,3}\s+status\b", re.IGNORECASE)
# The heading names nothing but the status, so "## Status codes" is not one.
EXACT_STATUS_HEADING = re.compile(r"^#{2,3}\s+status[\s:#]*$", re.IGNORECASE)
# A tag around a status, such as `<span>`. Its body holds no `<`, so the scan stays linear.
HTML_TAG = re.compile(r"<[^<>]*>")
BACKTICK = re.compile(r"`([^`\n]+)`")
BACKTICK_RUN = re.compile(r"`+")
SPAN_OR_COMMENT = re.compile(r"`+|<!--")
PATHLIKE = re.compile(r"^[A-Za-z0-9_.@+-][A-Za-z0-9_.@+/-]*$")
PLACEHOLDER = re.compile(r"YYYY|MM-DD|NNN|XXX|path/to", re.IGNORECASE)
FILE_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,8}$")
# Matched against a line with its leading blanks stripped, so one blank run stays linear.
TABLE_SEPARATOR = re.compile(r"\|?\s*:?-{3,}")
# A backtick fence takes no backtick after it, so ```` ```a``` ```` is a code span.
FENCE_OPEN = re.compile(r"`{3,}(?=[^`]*$)|~{3,}")
STATUS_WORDS = frozenset(
    {"accepted", "proposed", "draft", "approved", "superseded", "deprecated", "rejected"}
)
# An ADR number: one to six digits after any leading zeros, as file names allow. The digit
# bound keeps a long run of zeros or digits linear and keeps `int()` within its digit limit.
ADR_NUMBER = r"ADR-0*(\d{1,6})\b"
# The largest scan file adr_drift.py writes and report_adr.py reads.
SCAN_MAX_BYTES = 5_000_000
# The largest ADR file read. A larger one goes to read_errors unread.
ADR_MAX_BYTES = 1_000_000

SETUP = "Setup"

NUMBERING = "Numbering"
LINKS = "Links"
HISTORY = "History"
GROUPS = (SETUP, NUMBERING, LINKS, HISTORY)


EDGE_KEYS = (
    ("supersedes", "supersedes"),
    ("superseded-by", "superseded_by"),
    ("superseded_by", "superseded_by"),
)
EDGE_FIELDS = frozenset(key for key, _ in EDGE_KEYS)
FLOW_ITEM = re.compile(r"""(?:^|,)\s*('[^']*'|"[^"]*"|[^,]*)""")


def _field_value(value: str, key: str) -> str:
    value = value.strip()
    return value if key in EDGE_FIELDS else value.strip("'\"")


def _comment_start(value: str) -> int:
    # A comment starts at a `#` after a blank, outside a quoted value. A quote opens a quoted
    # value only at the start, or at an item of a `[...]` list, so an apostrophe inside plain
    # text opens nothing. One pass, since `\s+#` is quadratic.
    flow = value.startswith("[")
    quote = value[0] if value.startswith(("'", '"')) else ""
    opens, escaped = flow, False
    for index in range(1, len(value)):
        char = value[index]
        if escaped:
            escaped = False
        elif quote:
            if (quote == '"' and char == "\\") or (quote == "'" and value.startswith("''", index)):
                escaped = True
            elif char == quote:
                quote = ""
        elif value[index] == "#" and value[index - 1].isspace():
            return index
        elif opens and char in "'\"":
            quote, opens = char, False
        elif not char.isspace():
            opens = flow and char in "[,"
    return len(value)


def _strip_comment(value: str, *, keep_quotes: bool = False) -> str:
    # Drops a YAML comment and the blanks around the value.
    value = value[: _comment_start(value)].strip()
    return value if keep_quotes else value.strip("'\"")


def _scalar(raw: str, key: str) -> Any:
    # `raw` follows the blanks after the colon, so a leading `#` is all comment.
    value = "" if raw.startswith("#") else _strip_comment(raw, keep_quotes=True)
    if value.startswith("[") and value.endswith("]"):
        return [
            _field_value(match[1], key) for match in FLOW_ITEM.finditer(value[1:-1]) if match[1]
        ]
    return _field_value(value, key)


def _is_paragraph(line: str) -> bool:
    # Unindented words with no colon: YAML reads no key, comment, or list item there.
    return line[:1].isalpha() and " " in line.strip() and ":" not in line


def parse_frontmatter(lines: Sequence[str]) -> tuple[dict[str, Any], dict[str, int], int]:
    """Parse simple top-level YAML keys: (keys, 1-based line of each key, first body line index).

    A paragraph between the two `---` lines means the first one is a rule, not frontmatter.
    """
    if not lines or lines[0].strip() != "---":
        return {}, {}, 0
    keys: dict[str, Any] = {}
    key_lines: dict[str, int] = {}
    current: str | None = None
    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            return keys, key_lines, index + 1
        top = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if top:
            current = top.group(1)
            keys[current] = _scalar(top.group(2), current)
            key_lines[current] = index + 1
            continue
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and current is not None:
            existing = keys[current]
            values = existing if isinstance(existing, list) else []
            values.append(_field_value(_strip_comment(item.group(1), keep_quotes=True), current))
            keys[current] = values
        elif _is_paragraph(line):
            break
    return {}, {}, 0


def prose_lines(lines: Sequence[str], start: int = 0) -> Iterator[tuple[int, str]]:
    """Yield (1-based line number, text), skipping fenced code and HTML comments."""
    fence = ""  # the opening run of the fence that is still open
    commented = False
    for index in range(start, len(lines)):
        line = lines[index]
        stripped = line.lstrip()
        if fence:
            # Only the same character, at least as long, with nothing after it, closes.
            if stripped.startswith(fence) and not stripped.lstrip(fence[0]).strip():
                fence = ""
            continue
        if commented or stripped.startswith("<!--"):
            # On a line inside a comment or opening one, every comment is cut out and the
            # text between them stays live. A comment opened mid-line never spans lines.
            live, commented = _cut_comments(line, commented)
            if live.strip():
                yield index + 1, live
            continue
        opener = FENCE_OPEN.match(stripped)
        if opener:
            fence = opener.group()
            continue
        yield index + 1, _cut_closed_comments(line)


def _cut_closed_comments(line: str) -> str:
    # Cuts each mid-line `<!-- ... -->` that closes on its line and sits outside code spans.
    # A mid-line `<!--` with no closer stays text, so a stray one cannot hide the file.
    # One pass from the left: the span or comment that opens first hides the other. A run of
    # backticks closes at the next run of the same length, and one with no such run is text.
    if "<!--" not in line:
        return line
    last_run = {len(run[0]): run.start() for run in BACKTICK_RUN.finditer(line)}
    parts: list[str] = []
    copied = index = 0
    while token := SPAN_OR_COMMENT.search(line, index):
        start, index = token.span()
        if token[0] == "<!--":
            end = line.find("-->", index)
            if end < 0:
                break
            parts.append(line[copied:start])
            copied = index = end + 3
        elif last_run[index - start] > start:
            closer = next(
                run for run in BACKTICK_RUN.finditer(line, index) if len(run[0]) == index - start
            )
            index = closer.end()
    parts.append(line[copied:])
    return "".join(parts)


def _cut_comments(line: str, commented: bool) -> tuple[str, bool]:
    """The text outside `<!-- ... -->` on one line, and whether a comment is still open."""
    parts: list[str] = []
    index = 0
    while index < len(line):
        if commented:
            end = line.find("-->", index)
            if end < 0:
                return "".join(parts), True
            commented, index = False, end + 3
            continue
        start = line.find("<!--", index)
        if start < 0:
            parts.append(line[index:])
            break
        parts.append(line[index:start])
        commented, index = True, start + 4
    return "".join(parts), commented


def h1_number(text: str) -> int | None:
    match = re.match(rf"^#\s+{ADR_NUMBER}", text) or re.match(r"^#\s+0*(\d{1,6})\.\s", text)
    return int(match.group(1)) if match else None


def h1_form(text: str) -> str | None:
    if re.match(r"^#\s+ADR-\d+\s*:", text):
        return "adr-colon"
    if re.match(r"^#\s+\d+\.\s", text):
        return "number-dot"
    return None


def doc_status(frontmatter: dict[str, Any], lines: Sequence[str], start: int) -> str:
    """Return lowercase status text: frontmatter, then a Status section, then a Status line.

    An earlier Status line wins over a longer heading, such as "Status codes", and over a
    section whose first line starts with no status word.
    """
    value = frontmatter.get("status")
    if isinstance(value, str) and value:
        return value.lower()
    prose = list(prose_lines(lines, start))
    in_section = False
    fallback = ""
    for index, (_, line) in enumerate(prose):
        if STATUS_HEADING.match(line):
            if fallback and not EXACT_STATUS_HEADING.match(line):
                if in_section:
                    break
                continue
            in_section = True
            continue
        if in_section:
            if line.startswith("#"):
                break
            if line.strip():
                value = line.strip().lower()
                return value if not fallback or status_word(value) in STATUS_WORDS else fallback
            continue
        if not fallback:
            following = prose[index + 1][1] if index + 1 < len(prose) else ""
            fallback = _inline_status(line, following)
    return fallback


def _inline_status(line: str, following: str) -> str:
    # `Status: x`, a `- Status: x` bullet, or a two-cell `| Status | x |` row, else "".
    # A row with more cells is a table header, so `| Status | Deciders | Date |` names
    # columns, not a status. A two-cell row above a `|---|` separator is a header too,
    # unless its second cell is a status word, as in a key and value table.
    if line.lstrip().startswith("|"):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2 or cells[0].strip("*").lower() != "status":
            return ""
        value = cells[1].strip("*").strip().lower()
        header = TABLE_SEPARATOR.match(following.lstrip()) is not None
        return "" if header and status_word(value) not in STATUS_WORDS else value
    match = re.match(r"^\s*(?:[-*]\s+)?\**status\**\s*:\s*\**\s*(.+)$", line, re.IGNORECASE)
    return match.group(1).strip().lower() if match else ""


def status_word(status: str) -> str:
    """Return the first word, past any leading marks, tags or emoji, or `""` for none."""
    match = re.search(r"[a-z]+", HTML_TAG.sub(" ", status.lower()))
    return match.group(0) if match else ""


def clean_path(token: str) -> str | None:
    value = re.sub(r":\d+(?:-\d+)?$", "", token.strip())
    if not PATHLIKE.match(value) or "/" not in value or PLACEHOLDER.search(value):
        return None
    if value.startswith(("/", "~", "./", "..")) or ".." in value or "//" in value:
        return None
    last = value.rstrip("/").rsplit("/", 1)[-1]
    if not (value.endswith("/") or FILE_EXTENSION.search(last)):
        return None
    return value


def folder_rel(posix: str) -> str:
    """A folder's repo-relative path with the repository root as `""`, never `"."`."""
    return "" if posix == "." else posix


def rel_join(rel: str, name: str) -> str:
    """A file's repo-relative path: the bare name when its folder is the root."""
    return f"{rel}/{name}" if rel else name


def display_rel(rel: str) -> str:
    """A folder's path as shown in JSON and reports: `"."` for the repository root."""
    return rel or "."


PREFIXED_NAME = re.compile(r"ADR-(\d{1,6})[-_](.+)\.md\Z", re.IGNORECASE | re.ASCII)
PLAIN_NAME = re.compile(r"(\d{1,6})[-_](.+)\.md\Z", re.IGNORECASE | re.ASCII)
DATE_PREFIX = re.compile(r"^(?:\d{4}-\d{2}-\d{2}|\d{8})(?!\d)")
UNREAD_NAME = re.compile(r"(?:ADR-)?\d{1,6}[-_].+\.(?:mdx|adoc)\Z", re.IGNORECASE | re.ASCII)
# Link text and target never span a `[`, and a title is at most 300 characters, so each
# match attempt stops near the next `[`. That keeps a long line of brackets linear.
# Group 1 is an `<...>` destination, which may hold spaces; group 2 is a bare one.
INLINE_LINK = re.compile(
    r"\[[^\[\]\n]*\]\(\s*(?:<([^<>\[\]\n]+)>|<?([^()\[\]\s<>]+)>?)"
    r"(?:\s+\"[^\"\n]{0,300}\")?\s*\)"
)
REF_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(?:<([^<>\n]+)>|<?(\S+?)>?(?:\s|$))")
CODE_SPAN = re.compile(r"`[^`\n]*`")
PATH_RUN = re.compile(r"[\w.%/+~\\-]+")
# Bounded like ADR_NUMBER, so a hostile frontmatter value cannot overflow int().
BARE_NUMBER = re.compile(r"^\d{1,6}$")
ADR_REF = re.compile(rf"\b{ADR_NUMBER}")


def parse_name(name: str) -> tuple[str, int, int, str] | None:
    """Return (convention, number, digits, slug) for an ADR filename, else None."""
    match = PREFIXED_NAME.match(name)
    if match:
        return "ADR-NNN", int(match.group(1)), len(match.group(1)), match.group(2)
    match = None if DATE_PREFIX.match(name) else PLAIN_NAME.match(name)
    if match:
        return "NNNN", int(match.group(1)), len(match.group(1)), match.group(2)
    return None


def _links(line: str) -> Iterator[re.Match[str]]:
    masked = CODE_SPAN.sub(lambda match: " " * len(match[0]), line)
    ref = REF_LINK.match(masked)
    if ref:
        yield ref
    yield from INLINE_LINK.finditer(masked, ref.end() if ref else 0)


def _destination(match: re.Match[str]) -> str:
    return match[1] or match[2]


def link_targets(line: str) -> list[str]:
    return [_destination(match) for match in _links(line)]


def _decoded_target(raw: str) -> str:
    return unquote(re.split(r"[#?]", raw, maxsplit=1)[0], errors="surrogateescape")


def _unread_target(raw: str) -> bool:
    return UNREAD_NAME.fullmatch(Path(_decoded_target(raw)).name) is not None


def adr_link_target(raw: str) -> tuple[str, int] | None:
    target = _decoded_target(raw)
    if (
        not target
        or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target)
        or target.startswith(("/", "\\"))
    ):
        return None
    parsed = parse_name(os.path.basename(target))
    if parsed is None:
        return None
    return target, parsed[1]


def display_link_target(target: str) -> str:
    """Show undecodable filename bytes as URL escapes in findings."""
    try:
        target.encode("utf-8")
    except UnicodeEncodeError:
        return quote(target, errors="surrogateescape")
    return target


def adr_refs(text: str, include_paths: bool) -> list[tuple[int, str | None]]:
    """Keep paths on explicit references and scan the surrounding text for bare numbers."""
    refs: set[tuple[int, str | None]] = set()
    remaining = []
    start = 0
    for match in _links(text):
        raw = _destination(match)
        if parsed := adr_link_target(raw):
            target, number = parsed
            refs.add((number, target))
        elif not _unread_target(raw):
            continue
        remaining.append(text[start : match.start()])
        start = match.end()
    remaining.append(text[start:])
    prose = " ".join(remaining)

    def read_path(match: re.Match[str]) -> str:
        run = match.group()
        path = run.rstrip(".")
        if parsed := adr_link_target(path):
            target, number = parsed
            refs.add((number, target))
            return " "
        if _unread_target(path):
            return " "
        return run

    if include_paths:
        prose = PATH_RUN.sub(read_path, prose)
    refs.update((int(number), None) for number in ADR_REF.findall(prose))
    return sorted(refs, key=lambda ref: (ref[0], ref[1] or ""))


def frontmatter_refs(item: str) -> list[tuple[int, str | None]]:
    """Frontmatter also accepts bare paths and whole integers."""
    item = item.strip()
    quoted = item[:1] in {"'", '"'} and item[:1] == item[-1:]
    if quoted:
        item = item[1:-1]
    literal = quoted and not any(_links(item))
    if literal and _unread_target(item):
        return []
    if literal and (parsed := adr_link_target(item)):
        target, number = parsed
        return [(number, target)]
    found = adr_refs(item, include_paths=True)
    bare = item.strip()
    if not found and BARE_NUMBER.match(bare):
        return [(int(bare), None)]
    return found
