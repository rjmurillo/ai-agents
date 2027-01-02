#!/usr/bin/env python3
# taste-lint: ignore file-size. Two skills ship this file as one standalone copy, so a
# second module would need its own copy and parity test in each of them.
"""Redact secret/PII token shapes from free-text before it is emitted.

Issue #1975 / REQ-008 Sec F4 (CWE-209 information disclosure, CWE-532 sensitive
data in logs): halt-block `answer`/`evidence` fields and other free-text the
agent writes can carry a credential, token, or PII verbatim, and those fields
flow into PR descriptions, session logs, and tally files that land in git.

This is an in-process redactor for that free-text, NOT a repository secret
scanner (use CodeQL / gitleaks-class tooling for scanning committed code). It
replaces matched token shapes with `[redacted: <reason>]`.

Scope/caveat: apply to UNTRUSTED free-text (a proposer's Q3/Q4 answers, halt-
block evidence), not to structured fields that legitimately hold hex. The
`hex-secret` rule (>= 32 hex chars) matches a 40-char commit SHA or a 64-char
content hash, so do not run the default profile over a field whose contract is
"a git SHA"; pass include_hex=False there.

Exit codes (ADR-035): 0 = success (redactions may or may not have occurred),
2 = usage error.

Usage:
    redact_secrets.py [FILE]          # FILE or stdin -> redacted text on stdout
    echo "Bearer abc..." | redact_secrets.py
"""

from __future__ import annotations

import argparse
import re
import sys
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple, NoReturn

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.DOTALL
)
_BEARER_TOKEN = re.compile(r"\bBearer\s+[A-Za-z0-9._\-+/=~]{8,}", re.IGNORECASE)

# Ordered: multi-line and specific token shapes first, broad shapes last, so a
# specific match is not pre-empted by the generic hex rule.
_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", _PRIVATE_KEY),
    ("github-token", re.compile(r"\b(?:ghp|ghs|gho|ghu|ghr)_[A-Za-z0-9]{36,}\b")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("stripe-key", re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}\b")),
    ("aws-access-key-id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("bearer-token", _BEARER_TOKEN),
    # Unicode-aware local part and single-label domains (e.g. Alice@corp) are
    # matched: the TLD suffix is optional. This over-redacts handle-like shapes
    # such as foo@bar, which is the safe failure mode for untrusted free-text.
    (
        "email",
        re.compile(r"(?<![\w.%+\-])[\w.%+\-]+@[\w\-]+(?:\.[\w\-]+)*", re.UNICODE),
    ),
    # A 32+ hex run anywhere, even immediately after a word char like `_`; the
    # lookarounds bound the run by hex chars rather than \b word boundaries.
    ("hex-secret", re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])")),
]

# An App token is `ghs_APPID_JWT` since 2026, and a JWT starts with `eyJ`.
_APP_TOKEN_RULE = (
    "github-token",
    re.compile(r"ghs_[A-Za-z0-9.-]+_eyJ[A-Za-z0-9]{8}[A-Za-z0-9._-]*"),
)
# The new App token, and a token inside a word, which is also where a token after an escaped
# newline is. These rules can also hit a part of a variable name, such as
# `highs_x_client_secret`. So they run after the assignment step, which needs the name to
# mask its value.
_EMBEDDED_RULES: list[tuple[str, re.Pattern[str]]] = [
    _APP_TOKEN_RULE,
    ("github-token", re.compile(r"gh[oprsu]_[A-Za-z0-9]{36}[A-Za-z0-9_]*")),
    ("github-pat", re.compile(r"github_pat_[A-Za-z0-9_]{22,}")),
]

# The start of a key. It is not in a word of prose, such as `task-ant-` or `ask-ant-`. So two
# letters, or one `a`, can come right before a key only as the end of an escaped character or of a
# terminal code. One other letter or a digit can: most codes end in one, such as `ESC[K` of grep.
_KEY_START = (
    r"(?:(?<![A-Za-z]{2})(?:(?<![Aa])|(?<=[0-9\\][Aa]))"
    r"|(?<=\\u[0-9a-fA-F]{4})|(?<=\\x[0-9a-fA-F]{2})|(?<=%[0-9a-fA-F]{2})"
    r"|(?<=\x1b[Aa])|(?<=\x1b\[[Aa]))"
)
# These run after the names too: a key can touch a name, and a mask on both would hide the name.
_API_KEY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic-api-key", re.compile(_KEY_START + r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-project-key", re.compile(_KEY_START + r"sk-proj-[A-Za-z0-9_-]{20,}")),
    # A whole key has 35 characters here. A shorter one can be a key that a log cut.
    ("google-api-key", re.compile(_KEY_START + r"AIza[A-Za-z0-9_-]{20,}")),
]

_PLACEHOLDER = "[redacted: {reason}]"
_SERIALIZED_BACKSLASHES = r"(?<!\\)\\+"


def _json_key_word(word: str) -> str:
    """Match a credential-key word in literal or JSON Unicode-escaped form."""
    characters: list[str] = []
    for character in word:
        escaped_forms = {rf"{_SERIALIZED_BACKSLASHES}u{ord(character):04x}"}
        if character.isalpha():
            escaped_forms.add(rf"{_SERIALIZED_BACKSLASHES}u{ord(character.upper()):04x}")
        characters.append(rf"(?:{re.escape(character)}|{'|'.join(sorted(escaped_forms))})")
    return "".join(characters)


_CREDENTIAL_SEPARATOR_CHARACTER = (
    rf"(?:[ \t]|{_json_key_word('-')}|{_json_key_word('_')}|"
    rf"{_SERIALIZED_BACKSLASHES}u0020)"
)
_CREDENTIAL_SEPARATOR = rf"{_CREDENTIAL_SEPARATOR_CHARACTER}?"
_CREDENTIAL_NAMESPACE_CHARACTER = rf"(?:[A-Za-z0-9_ \t-]|{_SERIALIZED_BACKSLASHES}u[0-9a-f]{{4}})"
_CREDENTIAL_NAMESPACE = rf"{_CREDENTIAL_NAMESPACE_CHARACTER}*"
_AUTHORIZATION_KEY_WORD = _json_key_word("authorization")
_AUTHORIZATION_KEY = re.compile(rf"(?i){_AUTHORIZATION_KEY_WORD}")
_CREDENTIAL_KEY_BASE = (
    "(?:"
    + "|".join(
        (
            _json_key_word("api") + _CREDENTIAL_SEPARATOR + _json_key_word("key"),
            _json_key_word("access") + _CREDENTIAL_SEPARATOR + _json_key_word("key"),
            _json_key_word("private") + _CREDENTIAL_SEPARATOR + _json_key_word("key"),
            _json_key_word("client") + _CREDENTIAL_SEPARATOR + _json_key_word("secret"),
            _AUTHORIZATION_KEY_WORD,
            _json_key_word("access") + _CREDENTIAL_SEPARATOR + _json_key_word("token"),
            _json_key_word("refresh") + _CREDENTIAL_SEPARATOR + _json_key_word("token"),
            _json_key_word("password"),
            _json_key_word("passwd"),
            _json_key_word("secret"),
            _json_key_word("token"),
        )
    )
    + ")"
)
_CREDENTIAL_KEY = _CREDENTIAL_NAMESPACE + _CREDENTIAL_KEY_BASE
_CREDENTIAL_KEY_QUOTE = rf"(?:{_SERIALIZED_BACKSLASHES}[\"']|[\"'])?"
_CREDENTIAL_PREFIX_BODY = (
    rf"{_CREDENTIAL_KEY_QUOTE}{_CREDENTIAL_KEY}{_CREDENTIAL_KEY_QUOTE}\s*[:=]\s*"
)
_CREDENTIAL_ASSIGNMENT = re.compile(rf"(?i)((?<![A-Za-z0-9_\\ \t-]){_CREDENTIAL_PREFIX_BODY})")
_CREDENTIAL_ASSIGNMENT_AT_CURSOR = re.compile(rf"(?i)({_CREDENTIAL_PREFIX_BODY})")
_URL_MASK = "******"
# In escaped text, such as a JSON string in a log, a line break is a backslash and a letter.
_ESCAPED_BREAK = r"\\(?:[nrt]|u000[9ad])"
# Any backslash starts one, so a name after another escape or in a Windows path counts too. The
# mask of a URL or a private key also starts one: it can hide the only backslash of the line.
_ESCAPED_LINE = re.compile(rf"(?:\\|{re.escape(_URL_MASK)}|\[redacted: private-key\])[^\r\n]*")
_ESCAPED_SPACE = rf"(?:\s|(?<!\\)\\*{_ESCAPED_BREAK})"
_ESCAPED_LINE_GAP = f"{_ESCAPED_SPACE}*"
_AFTER_ESCAPED_BREAK = r"(?i:(?<=\\[nrt])|(?<=\\u000[9ad]))"
# A name can start right after a backslash: the letter of the escaped break then reads as the
# first letter of the name. A `u` escape is a name character itself. A start inside one would
# scan a long chain of them again from each one.
_ESCAPED_LINE_NAME = re.compile(
    r"(?i)(?:(?<![A-Za-z0-9_\\ \t-])|(?<=\\)(?!u[0-9a-f]{4}))"
    rf"{_CREDENTIAL_KEY_QUOTE}{_CREDENTIAL_KEY}{_CREDENTIAL_KEY_QUOTE}{_ESCAPED_LINE_GAP}[:=]"
)
_ESCAPED_LINE_VALUE = re.compile(
    rf"(?i){_ESCAPED_LINE_GAP}(?P<value>(?:(?:bearer|token|basic){_ESCAPED_SPACE}+)?)"
    r"(?P<kind>\\*[\"']|[\[{(|>]|)"
)
_AUTHORIZATION_QUOTE = rf"(?:{_SERIALIZED_BACKSLASHES}[\"']|[\"'])?"
_AUTHORIZATION_NAME = (
    rf"{_AUTHORIZATION_QUOTE}{_AUTHORIZATION_KEY_WORD}"
    rf"{_AUTHORIZATION_QUOTE}\s*[:=]\s*{_AUTHORIZATION_QUOTE}"
)
_AUTHORIZATION_VALUE = (
    rf"((?:[A-Za-z0-9._\-+/=~]|{_SERIALIZED_BACKSLASHES}/|"
    rf"{_SERIALIZED_BACKSLASHES}u[0-9a-f]{{4}})+)"
)
_AUTHORIZATION_WRAPPER = re.compile(
    rf"(?i)((?<![\w-]){_AUTHORIZATION_NAME}(?:bearer|token|basic)\s+){_AUTHORIZATION_VALUE}"
)
# This one never runs before the scan for names. The word after an escaped line break can be the
# name of the next credential, and a mask on the name would hide it from that scan.
_ESCAPED_AUTHORIZATION = re.compile(
    rf"(?i)((?:(?<![\w-])|{_AFTER_ESCAPED_BREAK}){_AUTHORIZATION_NAME}"
    rf"(?:bearer|token|basic){_ESCAPED_SPACE}+){_AUTHORIZATION_VALUE}"
)
_AUTHORIZATION_PLACEHOLDER = re.compile(r"(?i)(?:bearer|token|basic)\s+\*\*\*")
# A mask that ends its value. The mask of a header does so only at a closing quote with no character
# of a token or a variable after it. Other text after the mask can be the rest of the credential,
# also an escaped break: `CORP\tom` holds one. A mask with no scheme ends at an escaped break.
_MASKED_VALUE = re.compile(
    rf"{_AUTHORIZATION_PLACEHOLDER.pattern}"
    rf"(?=(?:\\*[\"'])+(?:\\*{_ESCAPED_BREAK}|(?![\w\\\"'$+/=~-])))"
    rf"|\*\*\*(?=\\*{_ESCAPED_BREAK})"
)
_QUOTE = re.compile(r"\\*[\"']")
_BACKSLASHES = re.compile(r"\\+")
_LINE_REST = re.compile(r"[^\r\n]*")
# A credential value in escaped text ends before one of these. The characters are the ones that
# end a value in the scan for plain text, so `)` is not one of them.
_VALUE_STOP = re.compile(rf"(?i)[\s,;}}\]]|\Z|(?P<slashes>\\*){_ESCAPED_BREAK}")
_QUOTE_TOKEN = re.compile(r"(?<!\\)\\*[\"']")
# What comes after a string in JSON or in a Python dict.
_AFTER_STRING = re.compile(r"[ \t]*(?:[}\]]|,\s*[\"'])")
_WORD_BEFORE_NAME = re.compile(r"\w[ \t]")
_QUOTE_IN_WORD = re.compile(r"(?<=\w)\\*[\"'](?=\w)")
# A URL with no login, such as `https://host`, can come before a field that holds an `@`. The URL
# then ends where its string ends: at a quote, a `,` or `:`, and the same quote again. Brackets and
# the quotes of the strings around it can come between. The counts have a limit, so a long run of
# quotes stays cheap.
_URL_STRING_END = re.compile(
    r"(?:\\*[\"'][}\])]{0,8}){0,4}(?P<quote>\\*[\"'])[}\])]{0,8}"
    rf"(?i:{_ESCAPED_LINE_GAP}[,:]{_ESCAPED_LINE_GAP})[{{\[(]{{0,8}}(?P=quote)"
)
_URL_SCHEME = re.compile(
    r"(?i)(?:(?<!\\)(?P<quote>\\*[\"']))?(?<![a-z0-9+.-])(?P<name>[a-z0-9+.-]+)://"
)
_URL_PORT = r"(?::(?:\d+|\$\{\w+\})?[)\]}>`.]{0,8})?"
_URL_USER = re.compile(r"[^/\s:@]+[:@]")
# A word starts in the scheme. In `x_https://` and `9https://` none does, so the scheme is not sure.
_URL_SCHEME_WORD = re.compile(r"(?i)\b[a-z]")
# The user can be empty, as in `redis://:password@host`. But `http://:8080` and `http://:$PORT` have
# a port and no login, so the `@` must come before each character that can end the URL.
_URL_PLAIN_LOGIN = re.compile(r"[^/\s@\"'\\,;&|?#(){}\[\]<>]+@")
_URL_LOGIN_END = re.compile(r"[@\s]")
_LINE_END = re.compile(r"[\r\n]")
# A host, then a path, or more text in the same string, such as a list of URLs or the options of a
# database.
_URL_NO_LOGIN = re.compile(
    rf"(?:\[[0-9A-Fa-f:.%]+\]|[^/\s:@\"'\\,;&?#|]+){_URL_PORT}(?=[/?#,;&|\"'\\]|\Z)"
    r"(?P<rest>[/?#][^\s@\"'\\|]*|[,;&|][^\s@\"'\\]*)?"
)
# A credential name in the text after a host. Each part of the text is read from one start only, so
# a long run of backslashes or of `u` escapes stays cheap.
_URL_CREDENTIAL = re.compile(
    rf"(?i)(?:[,;&?#|]|(?<!\\)\\*{_ESCAPED_BREAK}){_CREDENTIAL_KEY_QUOTE}[A-Za-z0-9_-]*"
    rf"{_CREDENTIAL_KEY_BASE}{_CREDENTIAL_KEY_QUOTE}[:=]"
)
# The start of a value in the text after a URL: a separator, then an opening quote if there is one.
_URL_NEXT_VALUE = re.compile(rf"[,;:=({{\[>](?:(?i:{_ESCAPED_LINE_GAP})(?P<quote>\\*[\"']))?")
# The text between a closed string and a value with no quotes: the quotes and brackets that close
# the strings around it, then one separator.
_URL_BEFORE_VALUE = re.compile(
    rf"(?:\\*[\"']|[}}\])]){{0,16}}(?:(?i:{_ESCAPED_LINE_GAP})[,;:=({{\[>])?"
)
# The rest of a value with no quotes. Text that can be the name of a next field is not a part of
# it, because the rules for names must still find that name.
_URL_VALUE_REST = re.compile(r"[^\s,;&?#|)}\]\"'\\:=]+(?=[\s,;&?#|)}\]\"'\\]|\Z)")
# A credential name, and the scheme of an authorization header if there is one. The value can go on
# after the end of the string or of the line if it starts with a quote, a bracket, or the mark of a
# YAML block.
_URL_OPEN_CREDENTIAL = re.compile(
    rf"(?i){_CREDENTIAL_KEY_BASE}{_CREDENTIAL_KEY_QUOTE}{_ESCAPED_LINE_GAP}[:=]{_ESCAPED_LINE_GAP}"
    rf"(?:(?:bearer|token|basic){_ESCAPED_SPACE}+)?(?P<value>\\*[\"']|[\[{{(|>])?"
)
# The end of any other value. The quotes and brackets that close the strings around it are not a
# part of it, but `it'\''s` goes on after its quotes.
_URL_PLAIN_VALUE_END = re.compile(r"(?<![\"'\\)>])[\"'\\)>]*(?:[\s,;}\]]|\Z)")
# A value in quotes or brackets that ends in the same text, with no other quote or bracket in it.
_URL_CLOSED_VALUE = re.compile(
    r"(?P<quote>\\*[\"'])[^\"'\r\n]*(?<!\\)(?P=quote)(?=[\s,;}\]])"
    r"|(?:\[[^\[\]{}()\"']*\]|\{[^\[\]{}()\"']*\}|\([^\[\]{}()\"']*\))"
)
# A scan for a closing bracket can read the whole text and find none. After this many, a value
# in brackets stops at its line end with no scan, so the time stays linear.
_MAX_FAILED_SCANS = 8
# The scans for the closing quotes of the values after the URLs of a line can together read this
# many times the length of the line after its first `@`.
_MAX_QUOTE_SCANS = 8
# The pattern for a closing quote holds the quote, and a long one takes long to compile. JSON that
# is escaped seven times has quotes of this length.
_MAX_QUOTE_LENGTH = 128
# Names that are also ordinary words, such as `Invalid credentials: token x`. They have a scan of
# their own. In the scan for the names above, `credentials:` would take the `password:` on its next
# line as the value, and the password would stay.
_BROAD_NAME_BODY = (
    r"(?:creds|credentials?|webhook(?:[ _-]?ur[il])?)(?P<quote>\\*[\"'])?[ \t]*"
    rf"(?P<separator>:=|={{1,3}}>?|:(?!:)){_ESCAPED_LINE_GAP}"
    rf"(?:(?:bearer|token|basic){_ESCAPED_SPACE}+)?"
)
_BROAD_NAME = re.compile(rf"(?i){_BROAD_NAME_BODY}")
# The same name as the start of a value, such as `webhook-url:` on the line after `credentials:`.
_INNER_BROAD_NAME = re.compile(rf"(?i)[\w.-]*{_BROAD_NAME_BODY}(?=[^\s,;}}\]])")
# The check for the string that holds a name reads at most this much text before the name.
_MAX_STRING_START = 4096
# CI reads the verdict of a review from the masked text, so a mask must not take a form that
# `scripts/ci/parse_ai_review_output.py` reads.
_VERDICT = re.compile(
    r"(?:(?i:verdict)\**:\**[ \t]*\[?[A-Z_]+(?![A-Za-z0-9:])\]?|\"verdict\"\s*:\s*\"[A-Z_]+\")"
)
_VERDICT_TAIL = 64
# This has no run of backslashes at its start: a search for one in a long run takes quadratic time.
_WORD_STOP = re.compile(rf"(?i)[\s,;}}\]]|{_ESCAPED_BREAK}")
_PLAIN_LITERAL = re.compile(r"(?i)true|false|null|none")
# The next name or the type of an exception, such as `password:` or `AssertionError:`.
_NEXT_NAME = re.compile(r"[A-Za-z_.]+:")
_MIN_PLAIN_VALUE = 8
_YAML_BLOCK_HEADER = re.compile(r"[|>](?:(?:[+-][1-9]?)|(?:[1-9][+-]?))?\s*(?:#.*)?")


@dataclass(frozen=True, slots=True)
class RedactionResult:
    """Redacted text plus the reasons that fired (in order, with duplicates)."""

    text: str
    reasons: tuple[str, ...]

    @property
    def redacted(self) -> bool:
        return bool(self.reasons)


def _apply_rules(text: str, rules: Iterable[tuple[str, re.Pattern[str]]]) -> RedactionResult:
    """Replace each match of ``rules``, in their order, with its placeholder.

    Returns:
        The new text, with one reason per replaced match.
    """
    reasons: list[str] = []
    out = text
    for reason, pattern in rules:
        out, count = pattern.subn(_PLACEHOLDER.format(reason=reason), out)
        reasons.extend([reason] * count)
    return RedactionResult(text=out, reasons=tuple(reasons))


def _shape_rules(*, include_hex: bool) -> list[tuple[str, re.Pattern[str]]]:
    return [rule for rule in _RULES if include_hex or rule[0] != "hex-secret"]


def redact(text: str, *, include_hex: bool = True) -> RedactionResult:
    """Return ``text`` with secret/PII token shapes replaced by placeholders.

    ``include_hex=False`` skips the broad ``hex-secret`` rule, for fields whose
    contract is a git SHA or other legitimate long-hex value.
    """
    # A key can hold a run of hex, so the rules for keys come before the one for hex. They come
    # after the one for App tokens, because a key can touch such a token and take its start.
    shapes = [*_shape_rules(include_hex=False), _APP_TOKEN_RULE, *_API_KEY_RULES]
    hex_rules = [rule for rule in _RULES if include_hex and rule[0] == "hex-secret"]
    return _apply_rules(text, [*shapes, *hex_rules, *_EMBEDDED_RULES])


class _QuotePositions(NamedTuple):
    """The end of each quote in a text, in text order, for each quote with its backslashes."""

    closing: defaultdict[str, list[int]]
    other: defaultdict[str, list[int]]


def _skip_outer_quotes(text: str, quote: str, position: int) -> tuple[str, int]:
    """Skip the quotes at ``position`` that close the strings around ``quote``.

    A string around another one is escaped at least one time less, so its quote is at most half as
    long. The skip thus stops after a few quotes. A single quote does not show how often its text
    is escaped, so any double quote can close the string around it.

    Returns:
        The last quote and the position after it.
    """
    while (outer := _QUOTE.match(text, position)) and (
        len(outer[0]) <= len(quote) // 2 or (quote == "'" and outer[0].endswith('"'))
    ):
        quote, position = outer[0], outer.end()
    return quote, position


def _quote_positions(text: str) -> _QuotePositions:
    """Find the quotes that can close a value in escaped text, and the ones that cannot.

    A closing quote comes before the end of a value, or before an escaped line break of the
    same depth. In a string escaped n times, a quote has 2**n - 1 backslashes and a line break
    has 2**(n - 1). A quote with no backslash does not show the depth. The quotes that close the
    text around the value can come first. A quote inside a word is a part of the value and is in
    neither list.

    Returns:
        The positions after the closing quotes and after the other ones.
    """
    positions = _QuotePositions(defaultdict(list), defaultdict(list))
    for token in _QUOTE_TOKEN.finditer(text):
        quote = token[0]
        kinds = {quote}
        # Backslashes escape each other in pairs. After an even number of them the quote can also
        # be one with no backslash, and the backslashes are then the end of the value. Other text
        # after the quote can be the rest of the credential.
        if len(quote) % 2 and _AFTER_STRING.match(text, token.end()):
            kinds.add(quote[-1])
        for kind in kinds:
            last_quote, end = _skip_outer_quotes(text, kind, token.end())
            depth = len(last_quote) // 2
            after = _VALUE_STOP.match(text, end)
            slashes = after["slashes"] if after else None
            if after and (slashes is None or not depth or depth == len(slashes) + 1):
                positions.closing[kind].append(token.end())
            elif not _QUOTE_IN_WORD.match(text, token.start()):
                positions.other[kind].append(token.end())
    return positions


def _first_after(positions: list[int], start: int) -> int:
    """Find the first of the sorted ``positions`` that is after ``start``.

    Returns:
        The position, or 0 if there is none.
    """
    index = bisect_right(positions, start)
    return positions[index] if index < len(positions) else 0


def _escaped_quoted_end(quotes: _QuotePositions, quote: str, start: int, line_end: int) -> int:
    """Find the end of a value that ``quote`` opens before ``start``.

    A value reaches a later line only if the next same quote closes it. An other quote before
    that shows that the value was cut, and the value then stops at ``line_end``, so the next
    lines of a log stay. The later lines of such a value stay readable.

    Returns:
        The position after the closing quote, or ``line_end``.
    """
    closing = _first_after(quotes.closing[quote], start)
    other = _first_after(quotes.other[quote], start)
    if closing and (closing <= line_end or not other or closing < other):
        return closing
    return line_end


def _escaped_line_values(
    text: str, value_end: Callable[[int], int | None]
) -> Iterator[tuple[int, int]]:
    """Find the value of each credential name that comes after a backslash on its line.

    The assignment scan reads such a name as a part of the value before it, or misses it.
    Here each name counts, also one inside the value of another name. ``value_end`` gives the
    end of the value in ``text`` at its argument, or None if a bracket there has no end. A value
    with no end stops at the end of its line.

    Yields:
        The start and end of each value. Values can overlap.
    """
    quotes: _QuotePositions | None = None
    # A later value of the same kind that starts inside a closed one ends where that one ends.
    # The scan thus stays linear when many values run to the same end.
    ends: defaultdict[str, int] = defaultdict(int)
    failed_scans = 0
    for line in _ESCAPED_LINE.finditer(text):
        for name in _ESCAPED_LINE_NAME.finditer(text, line.start(), line.end()):
            value = _ESCAPED_LINE_VALUE.match(text, name.end())
            if value and not _MASKED_VALUE.match(text, value.start("value")):
                kind, end = value["kind"], line.end()
                if value.end() > end and (rest := _LINE_REST.match(text, value.end())):
                    end = rest.end()
                if kind.endswith(("'", '"')):
                    quotes = quotes or _quote_positions(text)
                    end = _escaped_quoted_end(quotes, kind, value.end(), end)
                elif ends[kind] > value.end():
                    end = ends[kind]
                elif failed_scans < _MAX_FAILED_SCANS or kind not in {"[", "{", "("}:
                    if closed := value_end(value.start("kind")):
                        end = ends[kind] = closed
                    else:
                        failed_scans += 1
                yield value.start("value"), end


def _url_without_login(text: str, quote: str | None, start: int, at: int) -> re.Match[str] | None:
    """Match a URL with no login, if its string ends right after it.

    ``quote`` is the quote right before the URL, if there is one. Only the same quote, with the
    same number of backslashes, can then end the string. With a closing character or a separator
    after it, it does. Any other quote can be a part of a password, so it must look like the end of
    a string in JSON or in a Python dict.

    ``https://name:123`` can be a host with a port or a login cut by its closing quote. It is read
    as a host here.

    Returns:
        The match, or ``None`` if the text up to ``at`` can be a login.
    """
    url = _URL_NO_LOGIN.match(text, start, at)
    if url is None:
        return None
    end = url.end()
    if quote and not text.startswith(quote, end):
        return None
    if quote and text[end + len(quote)] in ")]}>,;:":
        return url
    return url if _URL_STRING_END.match(text, end, at) else None


def _url_value_end(quote: str) -> re.Pattern[str]:
    """Build the pattern for the closing ``quote`` of a value in the text after a URL.

    A value can end with backslashes. Each is then written as twice the length of the quote. Such a
    quote can also be a part of the value, as in the ``repr`` of a JSON text. It closes the value
    for sure only at the end of a line, or before a separator and the same quote again. A quote with
    no backslashes before it closes the value, but not before other text or the same quote: two
    quotes are one quote of a CSV or SQL value, and a shell joins strings with nothing between them.
    The group ``unsure`` holds all other quotes.

    Returns:
        A pattern that finds each such quote with the backslashes before it.
    """
    end = re.escape(quote)
    after = (
        rf"[}}\])]{{0,8}}(?:\Z"
        rf"|{_ESCAPED_LINE_GAP}[,:;]{_ESCAPED_LINE_GAP}[{{\[(]{{0,8}}{end})"
    )
    pairs = rf"(?:\\{{{2 * len(quote)}}})+"
    # After the quotes and brackets that close the strings around it, a separator or an end.
    closed = (
        rf"(?!{end})(?:\\{{0,{len(quote) - 1}}}[\"']|[}}\])>]){{0,16}}"
        rf"(?:[\s,;:=({{\[]|\Z|(?i:{_ESCAPED_SPACE}))"
    )
    return re.compile(
        rf"(?<!\\)(?:(?P<unsure>{end}(?!{closed})|{pairs}{end}(?!{after}))|(?:{pairs})?{end})"
    )


def _url_value_start(text: str, start: int, at: int) -> int:
    """Find where a value with no quotes starts after a string that closes at ``start``.

    Returns:
        The index after the separator, or ``start`` if there is none.
    """
    before = _URL_BEFORE_VALUE.match(text, start, at)
    return before.end() if before else start


def _url_string_end(text: str, quote: str, start: int, at: int, line_end: int) -> int | None:
    """Find the end of the string with this ``quote`` that starts at ``start``.

    After a quote that is not sure, only a closing quote after the ``@`` at ``at`` counts.

    Returns:
        The index after the closing quote, or ``None`` if there is none before ``line_end``.
    """
    is_sure = True
    end = None
    for closing in _url_value_end(quote).finditer(text, start, line_end):
        if closing["unsure"]:
            is_sure = False
        elif is_sure or closing.end() > at:
            end = closing.end()
            break
    return end


class _AtSign(NamedTuple):
    """An ``@`` after a URL, and the limits of the search for the value that holds it."""

    at: int
    line_end: int
    can_scan: bool


def _url_next_value(text: str, start: int, sign: _AtSign, *, named: bool) -> tuple[int, int]:
    """Find the value that holds the ``@`` of ``sign``, in the text after a URL.

    The scan steps over each string that closes before the ``@``. If that is not sure, the value
    starts in that string. A value with no quotes starts at ``start`` if a name is right before it
    (``named``), or else right after the closed string and its separator. No value goes on after
    ``line_end``. A value in quotes goes on to there without ``can_scan`` or with a very long quote.

    Returns:
        The start and end of the value, without its quotes.
    """
    at, line_end, can_scan = sign
    position = start
    value_start = start if named else _url_value_start(text, start, at)
    quote: str | None = None
    if first := _QUOTE.match(text, start, at):
        # With no name before it, this quote closes the string of the URL.
        position, quote = first.end(), first[0] if named else None
    while True:
        while quote is None:
            opening = _URL_NEXT_VALUE.search(text, position, at)
            if opening is None:
                rest = _URL_VALUE_REST.match(text, at)
                return value_start, rest.end() if rest else at
            position, quote = opening.end(), opening["quote"]
        if not can_scan or len(quote) > _MAX_QUOTE_LENGTH:
            return position, line_end
        closed_at = _url_string_end(text, quote, position, at, line_end)
        if closed_at is None or closed_at > at:
            return position, closed_at - len(quote) if closed_at else line_end
        position, quote = closed_at, None
        value_start = _url_value_start(text, position, at)


def _next_match(pattern: re.Pattern[str], text: str, start: int, known: int) -> int:
    """Find the first match at or after ``start``.

    ``known`` is the last result. It is still right if it is not before ``start``. Many URLs can
    come before one ``@``, and many ``@`` can be in one line, so this keeps the time linear.

    Returns:
        The index where the match begins, or the end of the text.
    """
    if known >= start:
        return known
    match = pattern.search(text, start)
    return match.start() if match else len(text)


def _url_credential_value(text: str, start: int, at: int) -> int | None:
    """Find the first credential name after a host.

    Returns:
        The index where its value begins, or ``None`` if there is no such name.
    """
    if _URL_NO_LOGIN.match(text, start, at) is None:
        return None
    name = _URL_CREDENTIAL.search(text, start, at)
    return name.end() if name else None


def _url_open_names(text: str) -> list[tuple[int, int]]:
    """Find each credential name and the end of its value.

    Returns:
        The start of the name and the end of its value. That end is after the text if the value does
        not surely end in the text. One list for all URLs keeps the time short.
    """
    names = []
    plain_end = -1
    for name in _URL_OPEN_CREDENTIAL.finditer(text):
        if name["value"] is None:
            plain_end = _next_match(_URL_PLAIN_VALUE_END, text, name.end(), plain_end)
            names.append((name.start(), plain_end))
            continue
        value = _URL_CLOSED_VALUE.match(text, name.start("value"))
        names.append((name.start(), value.end() if value else len(text) + 1))
    return names


def _url_end_before_name(names: list[tuple[int, int]], at: int, end: int) -> int:
    """Find where a mask must end, so that the rules for names still find a name after ``at``.

    Only a name with a value that goes on after ``end`` counts. The mask hides the other names with
    their values. The next search starts after the mask, so each name is read once.

    Returns:
        ``end``, if there is no such name.
    """
    for index in range(bisect_left(names, (at, 0)), len(names)):
        begin, stop = names[index]
        if begin >= end:
            break
        if stop > end:
            return begin
    return end


def _url_can_have_login(text: str, scheme: re.Match[str]) -> bool:
    """Check the text right after ``scheme`` for a user.

    Without a user, or with a scheme that is not sure, only a plain login up to the ``@`` counts.

    Returns:
        ``True`` if a login can start there.
    """
    return bool(
        _URL_PLAIN_LOGIN.match(text, scheme.end())
        or (
            _URL_SCHEME_WORD.search(text, scheme.start("name"), scheme.end("name"))
            and _URL_USER.match(text, scheme.end())
        )
    )


def _url_credentials(text: str, *, keep_names: bool) -> Iterator[tuple[int, int]]:
    """Find the user and password of each URL.

    A raw password can hold any character but white space, so a login goes on to the next ``@``. It
    stops before that only where the string that holds the URL ends. The ``@`` is then in the value
    of a later field. That value is found too, and so is the text after the host and port of the
    URL, because the rules for names know only some names, and a caller can turn them off. Text with
    no quotes does not show if it is a host or the start of a login. The mask then goes on to the
    ``@``, and to the end of the value if a credential name comes before it.

    A mask on a credential name after the ``@`` hides that name from the rules for names. If they
    run next (``keep_names``), a value stops before a name whose own value goes on after it.

    Yields:
        The start and end of each login and value. They can overlap.
    """
    at = first_at = line_end = -1
    names: list[tuple[int, int]] = []
    names_known = not keep_names
    masked_to = value_masked_to = scanned = 0
    for scheme in _URL_SCHEME.finditer(text):
        start = scheme.end()
        if scheme.start() < masked_to or not _url_can_have_login(text, scheme):
            continue
        at = _next_match(_URL_LOGIN_END, text, start, at)
        if not text.startswith("@", at):
            continue
        url = _url_without_login(text, scheme["quote"], start, at)
        after: int | None
        if url is None:
            masked_to = at
            yield start, at
            after = _url_credential_value(text, start, at)
        else:
            after = masked_to = url.end()
            if url["rest"]:
                yield url.start("rest") + 1, url.end()
        # One search finds the value, also when many URLs come before the same `@`, or when the
        # value holds more than one.
        if after is None or at < value_masked_to:
            continue
        if line_end < at:
            first_at, line_end, scanned = at, _next_match(_LINE_END, text, at, line_end), 0
        can_scan = scanned <= _MAX_QUOTE_SCANS * (line_end - first_at)
        sign = _AtSign(at, line_end, can_scan)
        value_start, value_end = _url_next_value(text, after, sign, named=url is None)
        scanned += value_end - at
        value_masked_to = at + 1
        if value_start < at:
            if not names_known:
                names, names_known = _url_open_names(text), True
            value_end = _url_end_before_name(names, at, value_end)
            value_masked_to = max(value_masked_to, value_end)
            yield value_start, value_end


def _merge_spans(
    spans: Iterable[tuple[int, int]], needs_mask: Callable[[int, int], bool]
) -> list[tuple[int, int]]:
    """Join the spans that overlap and need a mask, in text order.

    Returns:
        Sorted spans with no overlap.
    """
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        covered = merged[-1][1] if merged else 0
        # The check reads the value, so a span inside the last one skips it.
        if end <= covered or not needs_mask(start, end):
            continue
        if start < covered:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def _parts_around_verdicts(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Cut each verdict out of the value ``start`` to ``end``.

    Yields:
        The start and end of each part to mask, in text order. The space before a verdict is in no
        part, so the verdict keeps its own line.
    """
    # The value can end inside a verdict, so the search reads a little more.
    while verdict := _VERDICT.search(text, start, end + _VERDICT_TAIL):
        if verdict.start() >= end:
            break
        if part := text[start : verdict.start()].rstrip():
            yield start, start + len(part)
        start = verdict.end()
    if start < end:
        yield start, end


def _closes_string_of(name: re.Match[str]) -> bool:
    """Tell if the quote after ``name`` closes a string that starts before the name.

    Returns:
        True if the text after the quote is what comes after a string, and an odd number of these
        quotes comes before the name on its line, with and without the ones in a word, such as
        `it's` or `b'x'`. The string must also be a heading: a word before the name, and a `:`
        after it. In `['AWS_CREDS:', 'x']` the next string is the value. False for a name that
        has a quote at its end, because its string ends there, and for a long line.
    """
    text = name.string
    quote = _QUOTE.match(text, name.end())
    is_heading = name["separator"] == ":" and not name["quote"]
    if quote is None or not is_heading or not _AFTER_STRING.match(text, quote.end()):
        return False
    line = text[text.rfind("\n", 0, name.start()) + 1 : name.start()]
    if len(line) > _MAX_STRING_START or not _WORD_BEFORE_NAME.search(line, line.rfind(quote[0])):
        return False
    return all(part.count(quote[0]) % 2 for part in (line, _QUOTE_IN_WORD.sub("", line)))


def _broad_name_values(text: str, value_end: Callable[[int], int]) -> Iterator[tuple[int, int]]:
    """Find the value of each name of ``_BROAD_NAME``.

    In ``name: word`` with no quotes, a short word or one that is the next name is ordinary text.
    In an assignment, or after a name in quotes, only a literal such as ``false`` is. An inner name
    with a value of its own is not a value. After an assignment on the same line it is a part of
    that value. In escaped text a value can hold the next name, whose own value starts later, so
    the scan goes on from the last name inside a value. A quote that closes the string of the name
    is not the start of a value. A verdict inside a value is not masked.
    ``value_end`` gives the end of the value in ``text`` at its argument.

    Yields:
        The start and end of each value, in text order. Two values can overlap.
    """
    following = _BROAD_NAME.search(text)
    while name := following:
        start = name.end()
        following = _BROAD_NAME.search(text, start)
        is_plain = name["separator"] == ":" and not name["quote"]
        inner = _INNER_BROAD_NAME.match(text, start)
        if inner and (is_plain or "\n" in name[0]):
            continue
        if _closes_string_of(name):
            continue
        last_part = start
        while inner:
            last_part = inner.end()
            inner = _INNER_BROAD_NAME.match(text, last_part)
        stop = _WORD_STOP.search(text, start)
        word = text[start : stop.start() if stop else len(text)].rstrip("\\")
        if (stop and stop.start() == start) or word == "***" or _PLAIN_LITERAL.fullmatch(word):
            continue
        is_plain = is_plain and not _QUOTE.match(word) and not word.startswith(tuple("[{(|>"))
        if is_plain and (len(word) < _MIN_PLAIN_VALUE or _NEXT_NAME.fullmatch(word)):
            continue
        end = value_end(last_part)
        yield from _parts_around_verdicts(text, start, end)
        last = None
        while following and following.start() < end:
            last = following
            following = _BROAD_NAME.search(text, last.end())
        following = last or following


def _mask_url_credentials(text: str, *, keep_names: bool) -> RedactionResult:
    """Mask the credentials of each URL. ``keep_names`` is set if the rules for names run next.

    A mask on the first part of a token would hide it from its own rule, so the mask then covers
    all of it. The rules for names find a header on their own. A token whose mask holds no URL
    credential stays for its own rule, which gives a better reason. So does a private key that
    holds the whole mask.

    Returns:
        The masked text, with one reason for each mask.
    """
    keys = {key.span() for key in _PRIVATE_KEY.finditer(text)}
    shapes = [_BEARER_TOKEN]
    if not keep_names:
        shapes.append(_ESCAPED_AUTHORIZATION)
    tokens = [*keys, *(token.span() for shape in shapes for token in shape.finditer(text))]
    urls = [span for span in _url_credentials(text, keep_names=keep_names) if span[0] < span[1]]
    url_starts = sorted(start for start, _ in urls)
    cursor = 0
    masks = 0
    parts: list[str] = []
    for start, end in _merge_spans([*urls, *tokens], lambda *_: True):
        if bisect_left(url_starts, start) == bisect_left(url_starts, end):
            continue
        masks += 1
        if (start, end) in keys:
            continue
        parts += [text[cursor:start], _URL_MASK]
        cursor = end
    reasons = ("url-credential",) * masks
    return RedactionResult("".join([*parts, text[cursor:]]), reasons)


def redact_ci_sink(
    text: str,
    *,
    secret_values: Iterable[str] = (),
    redact_assignments: bool = True,
) -> RedactionResult:
    """Redact CI credentials using exact values, wrappers, and token shapes."""
    reasons: list[str] = []
    out = text
    installed_secrets = sorted(
        {secret for secret in secret_values if len(secret) >= 8},
        key=len,
        reverse=True,
    )
    for secret in installed_secrets:
        count = out.count(secret)
        if count:
            out = out.replace(secret, "***")
            reasons.extend(["environment-secret"] * count)

    out, authorization_count = _AUTHORIZATION_WRAPPER.subn(r"\1***", out)
    reasons.extend(["authorization-header"] * authorization_count)
    masked = _mask_url_credentials(out, keep_names=redact_assignments)
    out = masked.text
    reasons.extend(masked.reasons)
    shaped = _apply_rules(out, _shape_rules(include_hex=False))
    out = shaped.text
    reasons.extend(shaped.reasons)

    def _is_value_boundary(position: int) -> bool:
        if position >= len(out):
            return True
        return out[position].isspace() or out[position] in ",;}]"

    def _line_end(position: int) -> int:
        newline_positions = [
            candidate
            for candidate in (out.find("\n", position), out.find("\r", position))
            if candidate >= 0
        ]
        return min(newline_positions) if newline_positions else len(out)

    def _preceding_backslash_count(position: int) -> int:
        count = 0
        cursor = position - 1
        while cursor >= 0 and out[cursor] == "\\":
            count += 1
            cursor -= 1
        return count

    def _quote_prefix(value: str) -> str:
        quote = _QUOTE.match(value)
        return quote[0] if quote else ""

    def _quote_at(position: int) -> str:
        quote = _QUOTE.match(out, position)
        return quote[0] if quote else ""

    def _next_quote_candidate(position: int, quote: str) -> tuple[int, bool]:
        closing = out.find(quote, position)
        if closing < 0:
            return len(out), False
        if len(quote) == 1:
            escaped = bool(_preceding_backslash_count(closing) % 2)
        else:
            escaped = out[closing - 1] == "\\"
        return closing + len(quote), not escaped

    def _quoted_value_end(start: int, quote: str) -> int:
        position = start + len(quote)
        while position < len(out):
            tail_start, closes_value = _next_quote_candidate(position, quote)
            if not closes_value:
                position = tail_start
                continue
            if _is_value_boundary(tail_start):
                return tail_start
            position = tail_start
        return len(out)

    def _structured_value_end(start: int) -> int | None:
        closing_for = {"[": "]", "{": "}", "(": ")"}
        stack = [closing_for[out[start]]]
        position = start + 1
        quote = ""
        while stack and position < len(out):
            if quote:
                position, closes_value = _next_quote_candidate(position, quote)
                if closes_value:
                    quote = ""
                continue
            quote = _quote_at(position)
            if quote:
                position += len(quote)
                continue
            backslashes = _BACKSLASHES.match(out, position)
            if backslashes:
                position = backslashes.end()
                continue
            if out[position] in closing_for:
                stack.append(closing_for[out[position]])
            elif out[position] == stack[-1]:
                stack.pop()
            position += 1
        return None if stack else position

    def _yaml_block_value_end(start: int) -> int | None:
        if not out.startswith(("|", ">"), start):
            return None
        header_end = _line_end(start)
        if not _YAML_BLOCK_HEADER.fullmatch(out, start, header_end):
            return None
        line_start = (
            max(
                out.rfind("\n", 0, start),
                out.rfind("\r", 0, start),
            )
            + 1
        )
        assignment_line = out[line_start:start]
        key_indent = len(assignment_line) - len(assignment_line.lstrip(" "))
        position = header_end
        if position < len(out) and out[position] == "\r":
            position += 1
        if position < len(out) and out[position] == "\n":
            position += 1
        while position < len(out):
            block_line_end = _line_end(position)
            line = out[position:block_line_end]
            if line.strip():
                indent = len(line) - len(line.lstrip(" "))
                if indent <= key_indent:
                    return position
            position = block_line_end
            if position < len(out) and out[position] == "\r":
                position += 1
            if position < len(out) and out[position] == "\n":
                position += 1
        return len(out)

    def _closed_value_end(start: int) -> int | None:
        if out.startswith("[redacted:", start):
            closing = out.find("]", start)
            if closing >= 0:
                return closing + 1
        yaml_block_end = _yaml_block_value_end(start)
        if yaml_block_end is not None:
            return yaml_block_end
        if start < len(out) and out[start] in "[{(":
            return _structured_value_end(start)
        quote = _quote_at(start)
        if quote:
            return _quoted_value_end(start, quote)
        position = start
        while not _is_value_boundary(position):
            position += 1
        return position

    def _value_end(start: int) -> int:
        return _closed_value_end(start) or len(out)

    def _redacted_value(value: str) -> str | None:
        stripped = value.strip()
        placeholder = stripped
        placeholder_quote = _quote_prefix(placeholder)
        if (
            placeholder_quote
            and placeholder.endswith(placeholder_quote)
            and len(placeholder) > len(placeholder_quote) * 2
        ):
            placeholder = placeholder[len(placeholder_quote) : -len(placeholder_quote)]
        if (
            not stripped
            or _AUTHORIZATION_PLACEHOLDER.fullmatch(placeholder)
            or re.fullmatch(r"\[redacted: [^\]\\]+\]", stripped)
        ):
            return None
        leading_length = len(value) - len(value.lstrip())
        leading = value[:leading_length]
        scalar = value[leading_length:]
        trailing = ""
        if scalar.endswith("\r\n"):
            scalar = scalar[:-2]
            trailing = "\r\n"
        elif scalar.endswith(("\r", "\n")):
            trailing = scalar[-1]
            scalar = scalar[:-1]
        quote = _quote_prefix(scalar)
        if quote:
            closing = scalar.endswith(quote) and len(scalar) > len(quote)
            return f"{leading}{quote}***{quote if closing else ''}{trailing}"
        return f"{leading}***{trailing}"

    def _authorization_placeholder_end(prefix: str, start: int) -> int | None:
        if not _AUTHORIZATION_KEY.search(prefix):
            return None
        quote = _quote_at(start)
        content_start = start + len(quote)
        match = _AUTHORIZATION_PLACEHOLDER.match(out, content_start)
        if match is None:
            return None
        end = match.end()
        if quote and out.startswith(quote, end):
            end += len(quote)
        return end

    if redact_assignments:
        values: list[tuple[int, int]] = []
        cursor = 0
        while True:
            match = _CREDENTIAL_ASSIGNMENT.search(out, cursor)
            candidate_start = cursor
            while candidate_start < len(out) and out[candidate_start] in " \t":
                candidate_start += 1
            cursor_match = _CREDENTIAL_ASSIGNMENT_AT_CURSOR.match(out, candidate_start)
            if cursor_match is not None and (match is None or cursor_match.start() < match.start()):
                match = cursor_match
            if match is None:
                break
            value_start = match.end()
            value_end = _authorization_placeholder_end(match.group(1), value_start)
            if value_end is None:
                value_end = _value_end(value_start)
            values.append((value_start, value_end))
            cursor = value_end
        values.extend(_escaped_line_values(out, _closed_value_end))
        # A header here counts as an assignment, and a value found above can mask its scheme too.
        # The rule below that keeps the scheme would then hide a name from the scans.
        values.extend(header.span(2) for header in _ESCAPED_AUTHORIZATION.finditer(out))

        values.extend(_broad_name_values(out, _value_end))

        # Each value found is masked, so a value from one scan never uncovers another.
        redacted_parts: list[str] = []
        cursor = 0
        assignment_count = 0
        for start, end in _merge_spans(
            values, lambda start, end: _redacted_value(out[start:end]) is not None
        ):
            redacted_parts += [out[cursor:start], _redacted_value(out[start:end]) or "***"]
            assignment_count += 1
            cursor = end
        out = "".join([*redacted_parts, out[cursor:]])
        reasons.extend(["credential-assignment"] * assignment_count)

    out, authorization_count = _ESCAPED_AUTHORIZATION.subn(r"\1***", out)
    reasons.extend(["authorization-header"] * authorization_count)
    embedded = _apply_rules(out, [*_EMBEDDED_RULES, *_API_KEY_RULES])
    return RedactionResult(
        text=embedded.text,
        reasons=(*reasons, *embedded.reasons),
    )


class _QuietParser(argparse.ArgumentParser):
    """Parser whose usage errors never echo argv values.

    The tool exists to keep secrets out of logs; a mistyped argument may be a
    pasted secret, and the default message repeats it on stderr.
    """

    def error(self, _message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        print("redact_secrets.py: invalid arguments (values not echoed)", file=sys.stderr)
        raise SystemExit(2)


def _build_parser() -> argparse.ArgumentParser:
    parser = _QuietParser(
        prog="redact_secrets.py",
        description=(
            "Redact secret and PII token shapes from free text. Reads FILE, or "
            "stdin when FILE is omitted, and writes the redacted text to stdout."
        ),
        epilog=(
            "examples:\n"
            "  redact_secrets.py notes.txt\n"
            "  echo 'Bearer abc123def456ghi789' | redact_secrets.py\n\n"
            "exit codes (ADR-035): 0 success (redactions may or may not have "
            "occurred), 2 usage or read error."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="file to read; omit to read stdin (stdin must be piped, not a terminal)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    if args.file is None and (sys.stdin is None or sys.stdin.isatty()):
        print(
            "redact_secrets: no input. Pass FILE or pipe text on stdin, "
            "for example: echo 'text' | redact_secrets.py",
            file=sys.stderr,
        )
        return 2
    try:
        text = (
            open(args.file, encoding="utf-8").read() if args.file is not None else sys.stdin.read()
        )
    except (OSError, UnicodeDecodeError) as exc:
        print(f"redact_secrets: cannot read input ({type(exc).__name__})", file=sys.stderr)
        return 2
    sys.stdout.write(redact(text).text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
