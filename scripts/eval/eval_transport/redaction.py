"""Remove the gateway secrets from a text before it reaches a log or a result.

A Claude child on the gateway step holds the token, the custom headers and the
base URL, so its output can repeat them.
"""

from __future__ import annotations

import json
import os
import re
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

#: One UTF-8 character, a lone surrogate included, or one byte that is none.
_CHARACTER = re.compile(
    rb"[\x00-\x7f]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}|.",
    re.DOTALL,
)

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


def _decode(escape: re.Match[bytes]) -> bytes:
    if escape[0].startswith(b"%"):
        return unquote_to_bytes(escape[0])
    text: str = json.loads(b'"' + escape[0] + b'"')
    return text.encode("utf-8", "surrogatepass")


def _json_escapes(character: bytes) -> list[bytes]:
    """List the JSON escapes of one character.

    Returns:
        The pattern of the `\\u` form, and of the short form if there is one.
    """
    try:
        text = character.decode("utf-8", "surrogatepass")
    except UnicodeDecodeError:
        return []
    short = "\\/" if text == "/" else json.dumps(text, ensure_ascii=False)[1:-1]
    units = re.findall(r"....", text.encode("utf-16-be", "surrogatepass").hex())
    long = "".join(rf"\\u(?i:{unit})" for unit in units)
    # Two equal branches would double the time with each character, so leave out
    # a short form that is the character itself or its `\u` form.
    is_short = short != text and not short.startswith("\\u")
    return [long.encode()] + ([re.escape(short).encode()] if is_short else [])


@lru_cache(maxsize=256)
def _spellings(secret: bytes) -> re.Pattern[bytes]:
    """Build the pattern that finds a secret in each of its spellings.

    Each character can stand as it is, percent-encoded or as a JSON escape. The
    pattern reads the text from the first character of the secret, so a stray
    `\\` or `%` before it cannot change how the rest reads.

    Returns:
        The pattern. JSON doubles each backslash and plain text none, so a
        secret with one gets a branch for each. One branch for both would need
        exponential time on a long run of backslashes.
    """
    in_json, in_text = b"", b""
    for character in _CHARACTER.findall(secret):
        percent = b"".join(
            b"(?:%%(?i:%02x)|%s)" % (byte, re.escape(bytes([byte]))) for byte in character
        )
        escapes = _json_escapes(character)
        if character == b"\\":
            in_json += b"(?:%s|%%5[cC])" % b"|".join(escapes)
            in_text += b"(?:%s|%s)" % (escapes[0], percent)
        else:
            both = b"(?:%s)" % b"|".join([percent, *escapes])
            in_json, in_text = in_json + both, in_text + both
    return re.compile(in_json if in_json == in_text else in_json + b"|" + in_text)


def _secret_spans(data: bytes, secrets: set[bytes]) -> Iterator[tuple[int, int]]:
    """Find each secret in a text, as written, percent-encoded or JSON-escaped.

    Yields:
        The start and the end of each match, in whole characters.
    """
    # A secret that itself holds an escape can come back with that escape decoded.
    looks = {
        look for part in secrets for look in (_ESCAPE.sub(_decode, part), unquote_to_bytes(part))
    }
    for secret in secrets | looks:
        if len(secret) < _MIN_SECRET_LENGTH:
            continue
        for match in _spellings(secret).finditer(data):
            start, stop = match.span()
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
