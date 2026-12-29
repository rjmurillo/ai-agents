"""Remove the gateway secrets from a text before it reaches a log or a result.

A Claude child on the gateway step holds the token, the custom headers and the
base URL, so its output can repeat them.
"""

from __future__ import annotations

import json
import os
import re
from bisect import bisect_right
from functools import lru_cache
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl, unquote, unquote_to_bytes, urlsplit

from _claude_gateway import AUTH_TOKEN_ENV, BASE_URL_ENV, gateway_configured

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

__all__ = ["redact_gateway_secrets", "redact_gateway_values"]

#: A shorter part is no credential, and to remove it would damage the text.
_MIN_SECRET_LENGTH = 8

#: A path segment this long reads as a key, not as a word.
_KEY_SEGMENT_LENGTH = 16

#: Headers that carry no credential. Their values are ordinary words, and to
#: remove those would damage a result.
_PLAIN_HEADERS = frozenset(
    {"accept", "anthropic-beta", "anthropic-version", "content-type", "user-agent"}
)

#: The UTF-8 bytes that continue a character.
_INSIDE_CHARACTER = range(0x80, 0xC0)

#: One percent-encoded byte or one JSON escape, a surrogate pair as one.
_ESCAPE = re.compile(
    rb"%[0-9A-Fa-f]{2}|\\u[dD][89abAB][0-9A-Fa-f]{2}\\u[dD][c-fC-F][0-9A-Fa-f]{2}"
    rb"|\\u[0-9A-Fa-f]{4}|\\[\"\\/bfnrt]"
)

#: The same without the escapes that hold a letter. In `\new%2Fkey` the `n` can
#: be the first letter of a secret, so a second search reads it as a letter.
_ESCAPE_NO_LETTER = re.compile(rb"%[0-9A-Fa-f]{2}|\\[\"\\/]")

#: A fixed word of the result schema, such as `ACCEPTED`.
_STATUS_WORD = re.compile(r"[A-Z_]+")


def _gateway_secrets(env: Mapping[str, str]) -> list[str]:
    """Collect the token, the custom header values and what the base URL can hide.

    Returns:
        Each part a text could repeat, short and empty ones included.
    """
    parts = env.get(AUTH_TOKEN_ENV, "").split()
    # A child gets the headers only with the pair, so without it they cannot leak.
    headers = env.get("ANTHROPIC_CUSTOM_HEADERS", "") if gateway_configured(env) else ""
    for line in headers.splitlines():
        name, _, value = line.partition(":")
        if name.strip().lower() not in _PLAIN_HEADERS:
            parts += [word.rstrip(";,") for word in value.split()]
            parts += re.findall(r'"([^"]+)"', value)
            pairs = re.split(r"[\s;,]+", value)
            parts += [word.strip('"') for pair in pairs for word in (pair, pair.partition("=")[2])]
    raw = env.get(BASE_URL_ENV, "").strip()
    try:
        url = urlsplit(raw)
    except ValueError:
        return [*parts, raw]
    # A path can hold a key. A short segment can be a plain word, so take each
    # long segment, and the whole path when it is long enough to be a secret.
    hidden = [url.path.rstrip("/"), url.username or "", url.password or "", url.query]
    hidden += [part for part in url.path.split("/") if len(part) >= _KEY_SEGMENT_LENGTH]
    hidden += [part.partition("=")[2] if "=" in part else part for part in url.query.split("&")]
    values = [value for _, value in parse_qsl(url.query)]
    hidden += values + [value.replace(" ", "+") for value in values]
    return parts + hidden + [unquote(part) for part in hidden]


@lru_cache(maxsize=1024)
def _decode(escape: bytes) -> bytes:
    if escape.startswith(b"%"):
        return bytes.fromhex(escape[1:].decode())
    text: str = json.loads(b'"' + escape + b'"')
    return text.encode("utf-8", "surrogatepass")


def _unescape(
    data: bytes, escapes: re.Pattern[bytes] = _ESCAPE
) -> tuple[bytes, list[tuple[int, int]]]:
    """Decode each match of `escapes` once.

    Returns:
        The decoded bytes, and pairs of a position there and its position in
        `data`, one pair at each end of an escape.
    """
    pieces: list[bytes] = []
    marks = [(0, 0)]
    size = last = 0
    for match in escapes.finditer(data):
        decoded = _decode(match[0])
        pieces += [data[last : match.start()], decoded]
        size += match.start() - last
        last = match.end()
        marks += [(size, match.start()), (size + len(decoded), last)]
        size += len(decoded)
    return b"".join([*pieces, data[last:]]), marks


def _find_all(data: bytes, wanted: bytes) -> Iterator[tuple[int, int]]:
    """Find a secret in a text.

    Yields:
        The start and the end of each match.
    """
    start = data.find(wanted)
    while start >= 0:
        yield start, start + len(wanted)
        start = data.find(wanted, start + len(wanted))


def _secret_spans(data: bytes, secrets: set[bytes]) -> Iterator[tuple[int, int]]:
    """Find each secret in a text, as written, percent-encoded or JSON-escaped.

    Yields:
        The start and the end of each match, in whole characters.
    """
    for secret in secrets:
        yield from _find_all(data, secret)
    # Search the decoded text, so no spelling of a secret needs its own case. A
    # secret that itself holds an escape can come back with that escape decoded.
    looks = {look for part in secrets for look in (_unescape(part)[0], unquote_to_bytes(part))}
    for escapes in (_ESCAPE, _ESCAPE_NO_LETTER):
        yield from _decoded_spans(data, secrets | looks, escapes)


def _decoded_spans(
    data: bytes, secrets: set[bytes], escapes: re.Pattern[bytes]
) -> Iterator[tuple[int, int]]:
    """Find each secret in the decoded text.

    Yields:
        The start and the end of each match in `data`, in whole characters.
    """
    decoded, marks = _unescape(data, escapes)
    for secret in secrets:
        if len(secret) < _MIN_SECRET_LENGTH:
            continue
        for ends in _find_all(decoded, secret):
            near = [marks[bisect_right(marks, (end, len(data))) - 1] for end in ends]
            start, stop = (mark[1] + end - mark[0] for mark, end in zip(near, ends, strict=True))
            # A percent-encoded byte can equal a part of a character. Take it whole.
            while start and data[start] in _INSIDE_CHARACTER:
                start -= 1
            while stop < len(data) and data[stop] in _INSIDE_CHARACTER:
                stop += 1
            yield start, stop


def redact_gateway_secrets(text: str, environ: Mapping[str, str] = os.environ) -> str:
    """Remove the gateway token, custom header values and URL credentials.

    A child on the gateway step holds them, so a hub error or the agent under
    test can repeat them, also percent-encoded or escaped inside JSON.

    Returns:
        `text` with `[redacted]` in place of each one.
    """
    secrets = {
        part.encode("utf-8", "surrogatepass")
        for part in _gateway_secrets(environ)
        if len(part) >= _MIN_SECRET_LENGTH
    }
    if not secrets:
        return text
    data = text.encode("utf-8", "surrogatepass")
    pieces, last = [], 0
    for start, stop in sorted(_secret_spans(data, secrets)):
        if start >= last:
            pieces += [data[last:start], b"[redacted]"]
        last = max(last, stop)
    return b"".join([*pieces, data[last:]]).decode("utf-8", "surrogatepass")


def _is_status(key: object, value: object) -> bool:
    return key == "status" and isinstance(value, str) and bool(_STATUS_WORD.fullmatch(value))


def redact_gateway_values(value: object) -> object:
    """Apply `redact_gateway_secrets` to each string of a JSON value.

    A key stays: the result schema names every key, and a reader needs it. So
    does a fixed `status` word, which a header value can equal.

    Returns:
        The same shape. A tuple becomes a list, as in JSON.
    """
    match value:
        case str():
            return redact_gateway_secrets(value)
        case dict():
            return {
                key: item if _is_status(key, item) else redact_gateway_values(item)
                for key, item in value.items()
            }
        case list() | tuple():
            return [redact_gateway_values(item) for item in value]
        case _:
            return value
