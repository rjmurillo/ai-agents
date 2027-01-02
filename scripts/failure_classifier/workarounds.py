# taste-lint: ignore file-size. The text redactor belongs in its own module, but a new lib
# module takes the Hermes delivery pack to 400 files, over the 399-file budget (packMaxFiles).
"""Workaround candidates, recurring inline programs, and the friction block check.

The friction report asks a model to name, per workaround, what it hit, what it
did instead, and the permanent fix. The first two are computable from the
session transcript, so this module computes them and leaves only the judgment
to the model. Everything here is deterministic: no model call, no network, no
file read, no environment read. Input is the ``FailureEvent`` list that
``events_from_records`` builds, so there is one transcript parser.

Public functions here: ``workaround_candidates`` (a failed call, then a related
success) and ``unmarked_failures`` (a call marked as success whose output
states a failure). ``script_inventory.py`` holds the recurring inline programs
and scratch scripts. ``friction_block.py`` holds the check of the final text.

Every string that leaves this module passes ``redact_text`` and a length cap.

Stricter than ``scripts/redact_secrets.py`` on plain text: that script is the canonical
redactor, but it is a top-level script outside the mirrored lib packages, and
the mirror rewrites only ``scripts.<package>`` imports. A lib module cannot
import it in an installed plugin, so a redactor lives here.
``tests/test_failure_classifier_workarounds.py`` runs both over one corpus and
fails when this one passes a sample the canonical redactor changes.

Stdlib only.
"""

from __future__ import annotations

import posixpath
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.failure_classifier.classifier import (
    _DIGIT_RUN,
    _HEX_RUN,
    _WHITESPACE_RUN,
    SHELL_TOOLS,
    FailureEvent,
    check_command,
    failure_fingerprint,
    is_check_command,
    is_denial,
)
from scripts.failure_classifier.command_shape import action_heads, strip_cd_prefix
from scripts.failure_classifier.failure_noise import _ANSI, is_workaround_noise, names_a_blocker

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

COMMAND_MAX_CHARS = 300
ERROR_MAX_CHARS = 240
ERROR_MAX_LINES = 2
SAMPLE_MAX_CHARS = 300
SAMPLE_MAX_LINES = 3
FIX_MAX_CALLS = 3

# Same-family calls examined after a failure, and the most events scanned.
LOOKAHEAD = 5
SCAN_MAX_EVENTS = 50

# A later success counts as the same job when it shares this many command
# tokens and at least this share of the shorter command's tokens.
MIN_SHARED_TOKENS = 2
_TOKEN_MIN_CHARS = 2
MIN_OVERLAP = 0.6

# An embedded program shorter than this is a one-liner, not a script.
MIN_BODY_CHARS = 20
MIN_GROUP_COUNT = 2
SCRATCH_MARKERS: tuple[str, ...] = ("/scratch/", posixpath.join("/", "tmp", ""))
SCRIPT_SUFFIXES: tuple[str, ...] = (".py", ".sh", ".ps1", ".js", ".ts")

KIND_ALTERNATIVE = "alternative"
KIND_FIX_THEN_RETRY = "fix-then-retry"

_REDACTED = "[redacted]"
# A regex over a hostile 100 KB string must stay cheap. Text beyond this is cut
# back to the last whitespace before redaction, so no secret is split in half.
_REDACT_INPUT_MAX_CHARS = 20_000

_FLAG_NAME = r"--?(?:\w+-)*(?:password|passwd|token|secret|api[-_]?key)"
_KEY_NAME = r"(?:api[_-]?key|secret|token|passw(?:or)?d|passwd|credential|private[_-]?key)"
# One shell word: quoted parts (an escaped quote stays inside), escaped characters,
# and plain characters, joined. A closed quote may span lines, so a multiline
# secret is masked whole. An open quote runs to the end of its line. ``%s``
# takes extra characters that end a plain part.
_JOINED_PART = r"\"(?:[^\"\\]|\\[\s\S])*\"|\"(?:[^\"\\\n]|\\[\s\S])*$|'[^']*'|'[^'\n]*$|\\[\s\S]"
_SHELL_WORD = rf"(?:{_JOINED_PART}|[^\s\"'\\%s])+"
# In escaped text, such as a JSON string in a log, a line break is a backslash and a letter,
# and a quote has backslashes before it. The rules for plain text then read the next name as a
# part of a value, or miss it. The rules below find the value of each name, also of a name
# inside another value.
_ESCAPED_BREAK = r"\\(?:[nrt]|u000[9ad])"
_ESCAPED_SPACE = rf"(?:\s|(?<!\\)\\*{_ESCAPED_BREAK})"
_AFTER_ESCAPED_BREAK = r"(?i:(?<=\\[nrt])|(?<=\\u000[9ad]))"
# A flag with no value ends its line, or another flag follows it, so the next word is not its
# value. After a space, more than one backslash can also be a shell line continuation. The value
# is then on the next line.
_NO_FLAG_VALUE = (
    r"(?:[ \t=]|(?<!\\)\\+(?:t|u0009))*(?:[-\r\n]|(?:\\|(?<![ \t])\\+)(?:[nr]|u000[ad]))"
)
_SCHEME = rf"(?:(?:bearer|basic|token){_ESCAPED_SPACE}+)?"
_ESCAPED_VALUE_START = re.compile(rf"(?i){_ESCAPED_SPACE}*{_SCHEME}")
_LEADING_QUOTE = r"(?P<quote>\\+[\"'])?"


class _EscapedTextRule(NamedTuple):
    """How to find a credential value in escaped text.

    ``plain`` reads the characters of a value. For a shell word it stops at a quote or a
    backslash. ``joined`` reads one quoted part or escape that continues a shell word. ``part``
    reads up to an escaped quote that opens a quoted part of the value. For a shell word the
    quote can come after other characters. For the other rules it must come first.
    """

    name: re.Pattern[str]
    plain: re.Pattern[str]
    part: re.Pattern[str]
    joined: re.Pattern[str] | None = None


def _shell_word_rule(name: str, stops: str) -> _EscapedTextRule:
    plain = rf"[^\s\"'\\{stops}]"
    return _EscapedTextRule(
        re.compile(name),
        re.compile(rf"{plain}+"),
        re.compile(rf"(?:\\+(?![\\\"'])[\s\S]|{plain})*{_LEADING_QUOTE}"),
        # The quotes can belong to the text around the value. A part thus spans lines only if
        # its last quote does not open a word there.
        re.compile(
            r"\"(?:[^\"\\\n]|\\[\s\S])*\"|\"(?:[^\"\\]|\\[\s\S])*\"(?!(?<!\w\")\w)"
            r"|\"(?:[^\"\\\n]|\\[\s\S])*$"
            r"|'[^'\n]*'|'[^']*'(?!(?<!\w')\w)|'[^'\n]*$|\\[\s\S]",
            re.MULTILINE,
        ),
    )


_ESCAPED_TEXT_RULES: tuple[_EscapedTextRule, ...] = (
    _EscapedTextRule(
        re.compile(r"://[^\s/:@]+:"),
        re.compile(r"[^\s/@]+(?=@)"),
        re.compile(_LEADING_QUOTE),
    ),
    _EscapedTextRule(
        re.compile(rf"(?i)(?:\b|{_AFTER_ESCAPED_BREAK})bearer(?={_ESCAPED_SPACE})"),
        re.compile(r"[A-Za-z0-9._~+/=-]{8,}"),
        re.compile(_LEADING_QUOTE),
    ),
    _EscapedTextRule(
        re.compile(rf"(?i)authorization\\*[\"']?{_ESCAPED_SPACE}*[:=]"),
        re.compile(rf"(?i)(?:\\*[\"'])?{_SCHEME}(?:\\.|[^\s\"'&|;\\])*"),
        re.compile(_LEADING_QUOTE),
    ),
    _shell_word_rule(
        rf"(?i)(?:(?<!\w)|{_AFTER_ESCAPED_BREAK}){_FLAG_NAME}"
        rf"(?=[ \t=\"'\\])(?!{_NO_FLAG_VALUE})[ \t=]*",
        stops="",
    ),
    _shell_word_rule(
        rf"(?i){_KEY_NAME}[\w.-]{{0,24}}\\*[\"']?{_ESCAPED_SPACE}*[:=]", stops="&|;<>)"
    ),
)
_BEARER = re.compile(r"(?i)bearer\s+")
# The quotes, spaces, and backslashes around a value stay.
_VALUE_EDGE = " \t\r\n\f\v\"'\\"

_VALUE_STOP = re.compile(rf"(?i)[\s,;}}\])]|[.:!?](?=\s|\Z)|\Z|(?P<slashes>\\*){_ESCAPED_BREAK}")
_ESCAPED_QUOTE = re.compile(r"(?<!\\)\\+[\"']")
_LINE = re.compile(r"[^\n]+")
_QUOTE_AFTER = re.compile(r"\\*[\"']")
_MASK = re.compile(rf"(?i){re.escape(_REDACTED)}(?=\s|\Z|\\*{_ESCAPED_BREAK})")
_QUOTED_MASK = re.compile(rf"(?P<quote>\\+[\"']){re.escape(_REDACTED)}(?P=quote)")
_QUOTES_BEFORE = re.compile(r"(?<!\\)(?<!\\[\"'])(?:\\+[\"'])+\Z")
_OPENING_QUOTE = re.compile(r"(?<!\w)\\*[\"'](?=\w)")

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r".*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
    re.DOTALL,
)
# A token in plain text starts at a word boundary. After an escaped line break there is none.
_TOKEN_SHAPES: tuple[str, ...] = (
    r"(?:ghp|ghs|gho|ghu|ghr)_[A-Za-z0-9]{20,}\b",
    r"github_pat_[A-Za-z0-9_]{20,}\b",
    r"(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}\b",
    r"sk-[A-Za-z0-9_-]{20,}",
    r"(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    r"xox[baprs]-[A-Za-z0-9-]{10,}\b",
    r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b",
)
# The start of an API key, the same as ``_KEY_START`` in ``redact_secrets.py``. A key can come right
# after a terminal code or an escaped character. It is not in a word of prose, such as `task-ant-`.
_KEY_START = (
    r"(?:(?<![A-Za-z]{2})(?:(?<![Aa])|(?<=[0-9\\][Aa]))"
    r"|(?<=\\u[0-9a-fA-F]{4})|(?<=\\x[0-9a-fA-F]{2})|(?<=%[0-9a-fA-F]{2})"
    r"|(?<=\x1b[Aa])|(?<=\x1b\[[Aa]))"
)
_ESCAPED_TOKEN = re.compile(rf"{_AFTER_ESCAPED_BREAK}(?:{'|'.join(_TOKEN_SHAPES)})")
# A rule with a group masks the value of a name: what comes after the group. A rule with no group
# masks a shape: the full match, but the bearer rule keeps its scheme word.
# ``_plain_rule_spans`` depends on this.
_SECRET_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?i)\b(authorization[\"']?\s*[:=]\s*[\"']?)"
            r"(?:(?:bearer|basic|token)\s+)?(?:\\.|[^\s\"'&|;\\])+"
        ),
        r"\1" + _REDACTED,
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer " + _REDACTED),
    *((re.compile(rf"\b{shape}"), _REDACTED) for shape in _TOKEN_SHAPES),
    (re.compile(r"(://[^\s/:@]+:)[^\s/@]+(?=@)"), r"\1" + _REDACTED),
    (
        re.compile(
            rf"(?im)((?<!\w){_FLAG_NAME}"
            r"(?:[ \t=]+|(?=[\"'])))(?!-)" + _SHELL_WORD % ""
        ),
        r"\1" + _REDACTED,
    ),
    (
        re.compile(
            rf"(?i)({_KEY_NAME}[\w.-]{{0,24}}[\"']?\s*[:=]\s*)" + _SHELL_WORD % "&|;<>)",
            re.MULTILINE,
        ),
        r"\1" + _REDACTED,
    ),
    (
        re.compile(r"(?<![\w.%+\-])[\w.%+\-]+@[\w\-]+(?:\.[A-Za-z][\w\-]*)+", re.UNICODE),
        _REDACTED,
    ),
    # The new App token, and a token inside a word, which is also where a token after an
    # escaped newline is. This can also hit a part of a variable name, such as
    # `highs_x_client_secret`, or of an email address. So it runs after the assignment rule
    # and the email rule, which need the whole name and the whole address.
    (
        re.compile(
            # An App token is `ghs_APPID_JWT` since 2026, and a JWT starts with `eyJ`.
            r"ghs_[A-Za-z0-9.-]+_eyJ[A-Za-z0-9]{8}[A-Za-z0-9._-]*"
            r"|gh[oprsu]_[A-Za-z0-9]{20}[A-Za-z0-9_]*"
            r"|github_pat_[A-Za-z0-9_]{20,}"
        ),
        _REDACTED,
    ),
    (re.compile(_KEY_START + r"(?:sk-ant-|sk-proj-|AIza)[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])"), _REDACTED),
)


def _escaped_quote_end(text: str, quote: str, start: int) -> int:
    """Find the end of a part that ``quote`` opens before ``start``.

    It runs to the same quote with the same number of backslashes, also over real line
    breaks. An open one, as in a cut log, runs to the end of its line. If the next same quote
    is on a later line and opens a word, the first one is open too.

    Returns:
        The position after the closing quote, or the end of the line.
    """
    # The pattern starts with the quote itself, so the search is fast.
    closing = re.compile(rf"{re.escape(quote)}(?<!\\{re.escape(quote)})").search(text, start)
    line_end = text.find("\n", start)
    if line_end < 0:
        line_end = len(text)
    if closing and (closing.end() <= line_end or not _OPENING_QUOTE.match(text, closing.start())):
        return closing.end()
    return line_end


def _skip_outer_quotes(text: str, quote: str, position: int) -> tuple[str, int]:
    """Skip the quotes at ``position`` that close the strings around ``quote``.

    A string around another one is escaped at least one time less, so its quote is at most half as
    long. The skip thus stops after a few quotes. Each ``quote`` here has a backslash, so this does
    not need the rule for a single quote that ``redact_secrets.py`` has.

    Returns:
        The last quote and the position after it.
    """
    while (outer := _QUOTE_AFTER.match(text, position)) and len(outer[0]) <= len(quote) // 2:
        quote, position = outer[0], outer.end()
    return quote, position


def _ends_value(text: str, quote: str, position: int) -> bool:
    """Tell if a value can end at ``position``, after ``quote``.

    Returns:
        True before a space, a separator, or an escaped line break of the depth of the quote.
        The quotes that close the text around the value can come first.
    """
    quote, position = _skip_outer_quotes(text, quote, position)
    stop = _VALUE_STOP.match(text, position)
    if stop is None:
        return False
    return stop["slashes"] is None or len(stop["slashes"]) + 1 == len(quote) // 2


def _mask_start(text: str, start: int) -> int:
    """Find the mask that the value at ``start`` already is, from an earlier rule or run.

    The rules read on over an escaped quote or an escaped line break after such a value, and
    would mask the text there.

    Returns:
        The position of a mask that ends the value, or -1. A mask with no quotes ends it only
        before a space, a line break, or the end of the text. A value goes on after a separator
        such as a comma.
    """
    if quoted := _QUOTED_MASK.match(text, start):
        ends = _ends_value(text, quoted["quote"], quoted.end())
        return quoted.end("quote") if ends else -1
    return start if _MASK.match(text, start) else -1


class _QuoteEnds(NamedTuple):
    """What the quotes of a text end.

    ``closing`` holds each quote that closes the text around a value, as the second one does in
    `\\"token=x\\", \\"user\\"`. ``known`` keeps the end of a value for each quote that opens a
    part of it. Values that share a quote share the end.
    """

    closing: set[int]
    known: dict[int, int]


def _closing_quotes(text: str) -> set[int]:
    """Find each escaped quote that has an open partner before it on its line and can end a value.

    Returns:
        The positions of the quotes.
    """
    closing: set[int] = set()
    for line in _LINE.finditer(text):
        opened: set[str] = set()
        for quote in _ESCAPED_QUOTE.finditer(text, line.start(), line.end()):
            if quote[0] in opened and _ends_value(text, quote[0], quote.end()):
                closing.add(quote.start())
            opened ^= {quote[0]}
    return closing


def _quoted_parts_end(
    text: str, start: int, part: re.Match[str] | None, rule: _EscapedTextRule, quotes: _QuoteEnds
) -> int:
    """Find the end of the value at ``start`` from its first ``part``, over each quoted part.

    Returns:
        The position after the value.
    """
    end = start
    opened: list[int] = []
    while part:
        end = part.end()
        opening = part.start("quote")
        if opening < 0:
            break
        # A quote at the start of a part opens it, so a doubtful quote hides text, not a value.
        if opening > part.start() and opening in quotes.closing:
            end = opening
            break
        if opening in quotes.known:
            end = quotes.known[opening]
            break
        opened.append(opening)
        end = _escaped_quote_end(text, part["quote"], end)
        if _ends_value(text, part["quote"], end):
            break
        part = rule.part.match(text, end)
    quotes.known.update((opening, end) for opening in opened)
    return end


def _plain_ends(text: str, rule: _EscapedTextRule) -> list[int]:
    """Find, for each position, the end of the plain characters of a value that start there.

    Returns:
        One end per position. It is the position itself where no plain character is.
    """
    ends: list[int] = []
    for plain in rule.plain.finditer(text):
        ends += range(len(ends), plain.start())
        ends += [plain.end()] * len(plain[0])
    ends += range(len(ends), len(text) + 1)
    return ends


def _shell_word_end(
    text: str, start: int, joined: re.Pattern[str], plain_ends: list[int], known: dict[int, int]
) -> int:
    """Find the end of the shell word at ``start``.

    ``known`` keeps the end for each position between two parts, so many words that run to the
    same end read the text once.

    Returns:
        The position after the word.
    """
    passed: list[int] = []
    cursor = plain_ends[start]
    while cursor not in known:
        passed.append(cursor)
        part = joined.match(text, cursor)
        if part is None:
            known[cursor] = cursor
        else:
            cursor = plain_ends[part.end()]
    end = known[cursor]
    while passed:
        known[passed.pop()] = end
    return end


def _escaped_value_spans(
    text: str, rule: _EscapedTextRule, closing: set[int]
) -> Iterator[tuple[int, int]]:
    """Find the value of each name in ``text``. ``closing`` comes from ``_closing_quotes``.

    Yields:
        The start and end of each value. Values can overlap.
    """
    # Many values can run to the same end. A value that starts inside the plain characters of
    # an earlier one ends where that one ends, so the text there is read once.
    plain_end = 0
    plain_ends = _plain_ends(text, rule) if rule.joined else []
    known_words: dict[int, int] = {}
    part: re.Match[str] | None = None
    part_end = 0
    quotes = _QuoteEnds(closing, {})
    for name in rule.name.finditer(text):
        gap = _ESCAPED_VALUE_START.match(text, name.end())
        start = gap.end() if gap else name.end()
        if _mask_start(text, start) >= 0:
            continue
        if start >= part_end:
            part = rule.part.match(text, start)
            if part:
                part_end = part.start("quote") if part["quote"] else part.end()
        yield start, _quoted_parts_end(text, start, part, rule, quotes)
        if part and part.start("quote") == start:
            continue
        if rule.joined:
            yield start, _shell_word_end(text, start, rule.joined, plain_ends, known_words)
        elif start >= plain_end and (value := rule.plain.match(text, start)):
            plain_end = value.end()
            yield start, plain_end


def _plain_rule_spans(text: str) -> Iterator[tuple[int, int, bool]]:
    """Find what ``_SECRET_RULES`` mask when they run in their order.

    A rule reads the text that the rules before it left. ``origins`` maps that text back to
    the positions in the first text. The word ``Bearer`` that a rule writes has no position.

    Yields:
        The start and end of each masked part of the first text, and if it is the value of a
        name, not a shape such as an email address. Parts can overlap.
    """
    origins = list(range(len(text)))
    for pattern, replacement in _SECRET_RULES:
        new_text: list[str] = []
        new_origins: list[int] = []
        cursor = 0
        for match in pattern.finditer(text):
            kept = match.end(1) if pattern.groups else match.start()
            scheme = None if pattern.groups else _BEARER.match(text, kept, match.end())
            start = scheme.end() if scheme else kept
            # The rules read on after a mask that one of them wrote, so only a mask from the first
            # text counts.
            mask = _mask_start(text, start)
            if mask >= 0 and origins[mask] >= 0:
                continue
            masked = [origin for origin in origins[start : match.end()] if origin >= 0]
            if masked:
                yield masked[0], masked[-1] + 1, pattern.groups > 0
            replaced = match.expand(replacement)
            new_text += [text[cursor : match.start()], replaced]
            new_origins += origins[cursor:kept]
            new_origins += [-1] * (len(replaced) - (kept - match.start()))
            cursor = match.end()
        if cursor:
            text = "".join([*new_text, text[cursor:]])
            origins = new_origins + origins[cursor:]


def _without_edges(text: str, start: int, end: int) -> tuple[int, int]:
    """Leave out the ``_VALUE_EDGE`` characters at both ends of a value.

    Returns:
        The new start and end. The end is not after the start if no other character is left.
    """
    value = text[start:end]
    return end - len(value.lstrip(_VALUE_EDGE)), start + len(value.rstrip(_VALUE_EDGE))


def _escaped_text_masks(text: str) -> tuple[list[tuple[int, int]], set[int]]:
    """Find each part of ``text`` to mask, with the rules for plain text and for escaped text.

    The masks are the union of both, so they cover each character of a value that the plain
    rules mask, except after a value that is already a mask. Two masks with only quotes between
    them are one mask.

    Returns:
        The start and end of each mask, in order, and the start of each value of a name. Masks do
        not overlap. A value that starts inside a mask has a start that no mask has.
    """
    spans: list[tuple[int, int]] = []
    values: set[int] = set()
    for start, end, is_value in _plain_rule_spans(text):
        quoted = _ESCAPED_QUOTE.match(text, start)
        spans.append(_without_edges(text, start, end) if quoted else (start, end))
        if is_value:
            values.add(spans[-1][0])
    spans += [token.span() for token in _ESCAPED_TOKEN.finditer(text)]
    closing = _closing_quotes(text)
    for rule in _ESCAPED_TEXT_RULES:
        found = [_without_edges(text, *span) for span in _escaped_value_spans(text, rule, closing)]
        spans += found
        values.update(start for start, _ in found)
    masks: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        masked_to = masks[-1][1] if masks else -1
        if end <= max(start, masked_to):
            continue
        if masked_to < 0 or text[masked_to:start].strip("\\\"'"):
            masks.append((start, end))
        else:
            masks[-1] = (masks[-1][0], end)
    return masks, values


def _value_quotes(text: str, opening: int, start: int, end: int) -> tuple[int, int]:
    """Find the quotes to keep around the mask of a value, from the quotes next to it.

    The quotes before the mask run from ``opening`` to ``start``. The outermost one that is also
    after the mask stays, with its partner. The quotes between them were part of the value.

    Returns:
        Where the text before the mask ends, and where the text after it starts. With no pair,
        the quotes before the mask and the first quote after it go.
    """
    closing: dict[str, int] = {}
    position = end
    while after := _QUOTE_AFTER.match(text, position):
        closing.setdefault(after[0], position)
        position = after.end()
    for quote in _ESCAPED_QUOTE.finditer(text, opening, start):
        if quote[0] in closing:
            return quote.end(), closing[quote[0]]
    first = _QUOTE_AFTER.match(text, end)
    return opening, first.end() if first else end


def _redact_escaped_text(text: str) -> str:
    """Write each mask, and keep the quotes around the value of a name only as a pair.

    A second run reads an escaped quote alone before a mask as the start of a value, so
    ``_value_quotes`` keeps a quote only with its partner. With no quote before the mask, a quote
    after it goes if its partner is inside the mask. A shape with no name, such as an email
    address, is not the start of a value, so the quotes around it stay.

    Returns:
        The text with each masked part replaced by ``[redacted]``.
    """
    parts: list[str] = []
    cursor = 0
    masks, values = _escaped_text_masks(text)
    for start, end in masks:
        kept_end, next_cursor = start, end
        before = _QUOTES_BEFORE.search(text, cursor, start)
        after = _QUOTE_AFTER.match(text, end)
        if after and not before:
            # The quote stays if it closes the text around the value, not a masked quote.
            inside = _ESCAPED_QUOTE.findall(text, start, end).count(after[0])
            next_cursor = after.end() if inside % 2 else end
        elif before and start in values:
            kept_end, next_cursor = _value_quotes(text, before.start(), start, end)
        parts += [text[cursor:kept_end], _REDACTED]
        cursor = next_cursor
    return "".join([*parts, text[cursor:]])


def redact_text(text: str) -> str:
    """Replace secret and PII shapes in ``text`` with ``[redacted]``.

    Covers private keys, ``Authorization`` headers, bearer tokens, GitHub,
    Stripe, AWS, Slack, and JWT shapes, URL passwords, credential flags and
    ``KEY=value`` assignments for credential-named keys, email addresses, and
    hex runs of 32 or more. Over-redacting is the safe failure.

    Returns:
        The text with secret and PII shapes replaced by ``[redacted]``.
    """
    bounded = text
    if len(bounded) > _REDACT_INPUT_MAX_CHARS:
        head = bounded[:_REDACT_INPUT_MAX_CHARS]
        words = head.rsplit(None, 1)
        bounded = words[0] if words else ""
    bounded = _PRIVATE_KEY.sub(_REDACTED, bounded)
    if "\\" in bounded:
        return _redact_escaped_text(bounded)
    for pattern, replacement in _SECRET_RULES:
        bounded = pattern.sub(replacement, bounded)
    return bounded


def _clip(text: str, limit: int) -> str:
    """Collapse whitespace runs to one space, then cap at ``limit`` characters."""
    flat = _WHITESPACE_RUN.sub(" ", text).strip()
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3].rstrip() + "..."


def _snippet(text: str, limit: int) -> str:
    """Redact first, then cap, so a cut cannot leave half a secret."""
    return _clip(redact_text(text), limit)


def _normalize(text: str) -> str:
    """Hex runs to ``H``, digit runs to ``N``, whitespace collapsed."""
    return _WHITESPACE_RUN.sub(" ", _DIGIT_RUN.sub("N", _HEX_RUN.sub("H", text))).strip()


def _family(event: FailureEvent) -> str:
    return "shell" if event.tool in SHELL_TOOLS else event.tool


def _call_text(event: FailureEvent) -> str:
    """The text that identifies what a call did: the command, else the input."""
    if event.tool in SHELL_TOOLS:
        command = check_command(event.input)
        if command is not None:
            return command
    return event.input or ""


def _display_text(event: FailureEvent) -> str:
    """The text shown to a reader: the command, else the target, else the input."""
    if event.tool in SHELL_TOOLS:
        return _call_text(event)
    return event.target or event.input or ""


class WorkaroundCandidate(NamedTuple):
    """One failed call and the call that got the job done.

    ``kind`` is ``alternative`` when a related call with different input
    succeeded, and ``fix-then-retry`` when the same call succeeded after other
    successful calls ran between the failure and the retry. In the second case
    ``succeeded`` holds those intervening calls, not the retry.
    ``seen`` is how many failures with the same error collapsed into this one.
    ``first_index`` is the transcript position of the first failure.
    """

    tool: str
    failed: str
    error: str
    succeeded: str
    kind: str
    seen: int = 1
    first_index: int = 0


def _tokens(text: str) -> frozenset[str]:
    """Word parts of a call. A flag splits on ``-``, so ``--body-file`` shares ``body``."""
    parts = re.split(r"[\s;&|()<>`$\"'{}\[\],=:/.\-]+", text[:4000].lower())
    return frozenset(p for p in parts if len(p) >= _TOKEN_MIN_CHARS and not p.isdigit())


def _related(first: frozenset[str], second: frozenset[str]) -> bool:
    smaller = min(len(first), len(second))
    shared = len(first & second)
    return smaller > 0 and shared >= MIN_SHARED_TOKENS and shared / smaller >= MIN_OVERLAP


def _shape(text: str) -> tuple[frozenset[str], frozenset[str]]:
    """Word tokens and action heads of a call, without its ``cd <path> &&`` lead.

    Many calls in one session open with the same ``cd <worktree> &&``. Tokens
    from that path say where a call ran, not what it did.
    """
    body = strip_cd_prefix(text)
    return _tokens(body), action_heads(body)


_EXIT_CODE_LINE = re.compile(r"exit code \d+", re.IGNORECASE)
_TOOL_ERROR_TAG = re.compile(r"</?tool_use_error>", re.IGNORECASE)


def _error_lines(error: str) -> list[str]:
    """Error lines that carry a diagnostic: no blanks, no bare ``Exit code N``.

    Claude Code opens a failed Bash result with ``Exit code N``, so that line
    alone says nothing. A failure with no other line (``grep`` found no match)
    is not evidence of a gap.
    """
    lines = (_TOOL_ERROR_TAG.sub("", line).strip() for line in error.splitlines())
    return [line for line in lines if line and not _EXIT_CODE_LINE.fullmatch(line)]


# A line that is an error message: it opens with a failure word, alone or
# after a ``prog:`` prefix, or it holds a phrase tools use only for errors. A
# failure word in the middle of ordinary output (a commit subject, a status
# line) does not count: a compound command can exit non-zero and print only that.
_FAILURE_SCAN_LINES = 40
_ERROR_LINE = re.compile(
    r"^(?:[\w./()\[\]'\"-]{1,80}: ?){0,3}(?:error|fatal|fail(?:ed|ure)?|denied|invalid|unknown"
    r"|unrecogni[sz]ed|unable|cannot|can't|usage|refus(?:ed|ing)|rejected|missing|abort(?:ed)?"
    r"|unsupported|illegal|forbidden|unauthori[sz]ed|traceback \(most recent)\b"
    r"|no such file or directory|command not found|: not found|no matches found|not allowed"
    r"|not permitted|unable to \w|failed to \w|is required|timed out",
    re.IGNORECASE,
)

# A rejection by the user, in wording ``DENIAL_MARKERS`` (classifier.py) lacks.
# Seen in local transcripts on 2026-11-27. Not a gap in a tool or process.
_USER_REJECTION_MARKERS: tuple[str, ...] = ("doesn't want to take this action",)

# `set -o pipefail;` and similar lead a command that is still a check.
_SHELL_PRELUDE = re.compile(r"^\s*(?:set\s+[-+][A-Za-z]+(?:\s+[A-Za-z]+)?\s*(?:;|&&)\s*)+")

# A script the agent wrote under a scratch path and then ran. Its failures are
# development of throwaway code, not a gap in a process, script, skill, or tool.
_SCRATCH_SCRIPT_RUN = re.compile(
    r"[^\s\"'=]*(?:" + "|".join(re.escape(m) for m in SCRATCH_MARKERS) + r")"
    r"[^\s\"']*(?:" + "|".join(re.escape(s) for s in SCRIPT_SUFFIXES) + r")(?![\w])"
)


def _is_check(event: FailureEvent) -> bool:
    if event.check is not None:
        return event.is_check
    text = _call_text(event)
    # A check that runs after ``cd``, ``export``, or another command in the same
    # line is still a check: its non-zero exit is a verdict, not a gap.
    return (
        event.is_check
        or is_check_command(_SHELL_PRELUDE.sub("", text))
        or any(is_check_command(f"python3 {head}") for head in action_heads(text))
    )


def _has_failure_message(error: str) -> bool:
    lines = _error_lines(error)[:_FAILURE_SCAN_LINES]
    return any(_ERROR_LINE.search(_ANSI.sub("", line)[:400]) for line in lines)


def _is_rejection(error: str) -> bool:
    lowered = error.lower()
    return is_denial(error) or any(marker in lowered for marker in _USER_REJECTION_MARKERS)


def _is_candidate_failure(event: FailureEvent) -> bool:
    """A failed shell call that says why it failed and is not normal work.

    Shell only: scripts, hooks, and CLIs run there. A failed Edit, Read, Agent,
    or MCP call is mostly a slip or an outage, and a later success of the same
    tool is rarely a workaround. Denials, rejections, and runs of the agent's own
    scratch script never count. An error that names an outside blocker counts even
    from a check command. Checks and ``failure_noise`` kinds do not otherwise.
    """
    if event.ok or event.tool not in SHELL_TOOLS or _is_rejection(event.error):
        return False
    text = _call_text(event)
    if _SCRATCH_SCRIPT_RUN.search(text) is not None:
        return False
    return names_a_blocker(event.error) or (
        not _is_check(event)
        and _has_failure_message(event.error)
        and not is_workaround_noise(text, event.error)
    )


def _fix_calls(between: list[FailureEvent]) -> str:
    shown = between[:FIX_MAX_CALLS]
    return " ; ".join(_snippet(_display_text(call), COMMAND_MAX_CHARS) for call in shown)


# A commit that fails and then passes after the content changed is the normal
# edit loop. Staging and committing again is not a second route.
_COMMIT_LOOP = frozenset({"git add", "git commit"})


def _is_alternative(tokens: frozenset[str], heads: frozenset[str], later_text: str) -> bool:
    """A later call that reruns one of the failed call's programs another way.

    Shared words are not enough: a ``tail`` of the log the failed call wrote
    shares its path. The two calls must also share a program that acts.
    """
    later_tokens, later_heads = _shape(later_text)
    return bool((heads & later_heads) - _COMMIT_LOOP) and _related(tokens, later_tokens)


def _resolve(events: list[FailureEvent], index: int) -> tuple[str, str] | None:
    """The ``(kind, succeeded)`` that resolves the failure at ``index``, or None.

    Scans the next ``LOOKAHEAD`` same-family calls, within ``SCAN_MAX_EVENTS``
    events. An identical call that succeeds with nothing between is a transient
    retry: None. An identical retry after other successful calls is
    ``fix-then-retry``, even when one of them is related to the failure. An edit
    between the failure and an identical retry means the code was fixed, which is
    a fix and not a workaround, unless a related call already worked.

    Returns:
        The ``(kind, succeeded)`` that resolves the failure at ``index``, or None.
    """
    failed = events[index]
    family = _family(failed)
    failed_text = _call_text(failed)
    failed_id = failed_text.strip()
    failed_tokens, failed_heads = _shape(failed_text)
    between: list[FailureEvent] = []
    alternative: tuple[str, str] | None = None
    edited = False
    seen = 0
    for later in events[index + 1 : index + 1 + SCAN_MAX_EVENTS]:
        if _family(later) != family:
            edited = edited or (later.ok and later.edit_tool)
            continue
        seen += 1
        if seen > LOOKAHEAD:
            break
        if not later.ok or _FAILURE_LINE.search(_ANSI.sub("", later.error or "")):
            continue
        later_text = _call_text(later)
        if later_text.strip() == failed_id:
            if edited:
                return alternative
            return (KIND_FIX_THEN_RETRY, _fix_calls(between)) if between else None
        if alternative is None and _is_alternative(failed_tokens, failed_heads, later_text):
            alternative = (KIND_ALTERNATIVE, _snippet(_display_text(later), COMMAND_MAX_CHARS))
        if action_heads(strip_cd_prefix(later_text)):
            between.append(later)
    return alternative


def workaround_candidates(events: Iterable[FailureEvent]) -> list[WorkaroundCandidate]:
    """Failed calls that were later worked around, in transcript order.

    A candidate is a failed call that is not a permission denial, not the verdict
    of a check, and carries an error line beyond ``Exit code N``, followed by a
    successful call of the same tool family that is either a related call with
    different input or an identical retry that follows other successful calls.
    Failures that share an error collapse into one candidate with a count.

    A candidate is a lead, not a verdict. The model decides which are real
    friction.

    Returns:
        Failed calls that were later worked around, in transcript order.
    """
    ordered = list(events)
    grouped: dict[str, WorkaroundCandidate] = {}
    for index, event in enumerate(ordered):
        if not _is_candidate_failure(event):
            continue
        resolved = _resolve(ordered, index)
        if not resolved:
            continue
        kind, succeeded = resolved
        lines = _error_lines(event.error)
        shown = _error_lines(redact_text(event.error))[:ERROR_MAX_LINES]
        key = failure_fingerprint(event.tool, "\n".join(lines)) or event.tool
        existing = grouped.get(key)
        if existing is not None:
            grouped[key] = existing._replace(seen=existing.seen + 1)
            continue
        grouped[key] = WorkaroundCandidate(
            tool=event.tool,
            failed=_snippet(_display_text(event), COMMAND_MAX_CHARS),
            error=_snippet(" | ".join(shown), ERROR_MAX_CHARS),
            succeeded=succeeded,
            kind=kind,
            seen=1,
            first_index=index,
        )
    return list(grouped.values())


UNMARKED_MAX = 20

# A line that states a failure outright. A harness marks a call as failed by
# its exit code, so a pipeline that ends in ``tail``, a background run, or a
# log read reports success while its output says the step failed.
_FAILURE_LINE = re.compile(
    r"(?m)^.*(?:Traceback \(most recent call last\)|\bFAILED \(exit \d+\)"
    r"|\bexited with -?[1-9]\d*|^(?:ERROR|error|fatal): \S|\bRefusing to \w"
    r"|: command not found|\bModuleNotFoundError\b).*$"
)


class UnmarkedFailure(NamedTuple):
    """A shell call the harness marked as success whose output states a failure.

    ``seen`` is how many calls printed the same line. ``first_index`` is the
    transcript position of the first one.
    """

    command: str
    line: str
    seen: int = 1
    first_index: int = 0


def unmarked_failures(events: Iterable[FailureEvent]) -> list[UnmarkedFailure]:
    """Shell calls marked as success whose output carries a failure line.

    A lead for the model, weaker than a candidate: the line can be quoted
    text. Check commands are skipped. Calls that print the same line collapse
    into one entry. At most ``UNMARKED_MAX`` entries, in transcript order.

    Returns:
        Shell calls marked as success whose output carries a failure line.
    """
    grouped: dict[str, UnmarkedFailure] = {}
    for index, event in enumerate(events):
        if not event.ok or event.tool not in SHELL_TOOLS or _is_check(event):
            continue
        match = _FAILURE_LINE.search(_ANSI.sub("", event.error or ""))
        if not match:
            continue
        key = _normalize(match.group(0))
        existing = grouped.get(key)
        if existing is not None:
            grouped[key] = existing._replace(seen=existing.seen + 1)
        elif len(grouped) < UNMARKED_MAX:
            grouped[key] = UnmarkedFailure(
                command=_snippet(_display_text(event), COMMAND_MAX_CHARS),
                line=_snippet(match.group(0), ERROR_MAX_CHARS),
                first_index=index,
            )
    return list(grouped.values())
