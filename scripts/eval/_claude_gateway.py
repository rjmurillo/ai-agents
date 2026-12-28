"""The Claude gateway pair: `ANTHROPIC_BASE_URL` plus `ANTHROPIC_AUTH_TOKEN`.

A gateway, such as a local CLIProxy hub, takes both. Claude Code ranks the
auth token above `CLAUDE_CODE_OAUTH_TOKEN`, so when both are exported the
gateway is what authenticates. `_claude_cli` resolves it first through
`gateway_preempt` and records the step as `gateway`. `endpoint_host` names the
host a run reached, for reports. `require_reachable_gateway` stops a run on a
hub that is down before the CLI spends its own timeout on it. Nothing here
returns the token or sends it anywhere.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import ssl
import threading
from bisect import bisect_right
from concurrent.futures import Future
from functools import lru_cache
from typing import IO, TYPE_CHECKING, override
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, unquote, unquote_to_bytes, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
    getproxies_environment,
    proxy_bypass,
)

from _cli_credentials import STEP_GATEWAY, ResolvedCredential
from _eval_errors import GatewayUnusableError

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from http.client import HTTPMessage

__all__ = [
    "AUTH_TOKEN_ENV",
    "BASE_URL_ENV",
    "DEFAULT_ENDPOINT_HOST",
    "GATEWAY_ONLY_ENV",
    "endpoint_host",
    "gateway_configured",
    "gateway_preempt",
    "redact_gateway_secrets",
    "redact_gateway_values",
    "require_reachable_gateway",
    "url_host",
    "usable_base_url",
]

#: The gateway pair. Both reach the child together or not at all: a base URL
#: alone would send the OAuth seat token to that host.
BASE_URL_ENV = "ANTHROPIC_BASE_URL"
AUTH_TOKEN_ENV = "ANTHROPIC_AUTH_TOKEN"

#: Names that may carry a credential other than the one a non-gateway step
#: records. They reach a Claude child only on the `gateway` step.
GATEWAY_ONLY_ENV = frozenset({BASE_URL_ENV, AUTH_TOKEN_ENV, "ANTHROPIC_CUSTOM_HEADERS"})

#: The host a run reaches when no base URL is exported.
DEFAULT_ENDPOINT_HOST = "api.anthropic.com"

#: What `endpoint_host` returns for a base URL with no readable host.
UNPARSEABLE_HOST = "unparseable"

#: Seconds a gateway gets to answer before the run stops.
PROBE_TIMEOUT_SECONDS = 5.0

#: What a proxy sends when it refuses the call or the host behind it is silent.
_PROXY_GOT_NO_ANSWER = frozenset({407, 502, 503, 504})

#: Whether each base URL answered in this process, directly or through the
#: proxy. A run asks each one once, so a hung hub costs one timeout and not one
#: per call.
_ANSWERED: dict[tuple[str, bool], bool] = {}
_PROBE_LOCK = threading.Lock()


def gateway_configured(environ: Mapping[str, str]) -> bool:
    """True when both halves of the gateway pair are set and non-blank."""
    return bool(environ.get(BASE_URL_ENV, "").strip()) and bool(
        environ.get(AUTH_TOKEN_ENV, "").strip()
    )


def gateway_preempt(environ: Mapping[str, str]) -> ResolvedCredential | None:
    """The `preempt` source for the Claude credential spec. Carries no secret."""
    return ResolvedCredential(STEP_GATEWAY) if gateway_configured(environ) else None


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
    # A path can hold a key. A short segment can be a plain word, so take the
    # whole path and each long segment.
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


def _unescape(data: bytes) -> tuple[bytes, list[tuple[int, int]]]:
    """Decode each percent-encoded byte and each JSON escape once.

    Returns:
        The decoded bytes, and pairs of a position there and its position in
        `data`, one pair at each end of an escape.
    """
    pieces: list[bytes] = []
    marks = [(0, 0)]
    size = last = 0
    for match in _ESCAPE.finditer(data):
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
    # Search the decoded text, so no spelling of a secret needs its own case. A
    # secret that itself holds an escape can come back with that escape decoded.
    decoded, marks = _unescape(data)
    spans = [span for secret in secrets for span in _find_all(data, secret)]
    looks = {look for part in secrets for look in (_unescape(part)[0], unquote_to_bytes(part))}
    for secret in secrets | looks:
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
            spans.append((start, stop))
    pieces, last = [], 0
    for start, stop in sorted(spans):
        if start >= last:
            pieces += [data[last:start], b"[redacted]"]
        last = max(last, stop)
    return b"".join([*pieces, data[last:]]).decode("utf-8", "surrogatepass")


def redact_gateway_values(value: object) -> object:
    """Apply `redact_gateway_secrets` to each string of a JSON value.

    A key stays: the result schema names every key, and a reader needs it.

    Returns:
        The same shape. A tuple becomes a list, as in JSON.
    """
    match value:
        case str():
            return redact_gateway_secrets(value)
        case dict():
            return {key: redact_gateway_values(item) for key, item in value.items()}
        case list() | tuple():
            return [redact_gateway_values(item) for item in value]
        case _:
            return value


def endpoint_host(environ: Mapping[str, str]) -> str:
    """Name the endpoint a `claude-cli` run reaches. Never the token or path.

    Returns:
        The host, with its port when the URL names one.
    """
    raw = environ.get(BASE_URL_ENV, "").strip()
    return url_host(raw) if raw else DEFAULT_ENDPOINT_HOST


def url_host(raw: str) -> str:
    """Name the host in a URL, for a report.

    Userinfo in the URL is dropped, so a credential embedded there is not
    recorded.

    Returns:
        The host, with port. An unparseable URL reads as `unparseable`, not as
        a default host, because the default would misstate where the run went.
    """
    try:
        parts = urlsplit(raw)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return UNPARSEABLE_HOST
    if not host:
        return UNPARSEABLE_HOST
    shown = f"[{host}]" if ":" in host else host
    return f"{shown}:{port}" if port is not None else shown


def usable_base_url(environ: Mapping[str, str]) -> bool:
    """Check that the base URL starts with http(s):// and names a real host.

    The host must be ASCII with no `%`. Python and Node read other hosts by
    different rules, so the check could ask one host and the CLI call another.

    Returns:
        True when the CLI and this process would both read the URL the same way.
    """
    if endpoint_host(environ) == UNPARSEABLE_HOST:
        return False
    raw = environ.get(BASE_URL_ENV, "").strip()
    parts = urlsplit(raw)
    host = parts.hostname or ""
    if not host.isascii() or "%" in host:
        return False
    try:
        host.encode("idna")  # an empty label or one over 63 characters
    except UnicodeError:
        return False
    # `urlsplit` drops a tab or a newline without a word, so look at the raw text.
    # Node reads a backslash as a slash, so it would name another host.
    return parts.scheme in {"http", "https"} and re.search(r"[\s\\\x00-\x1f\x7f]", raw) is None


class _NoRedirect(HTTPRedirectHandler):
    """A redirect is an answer. To follow it would check another host."""

    @override
    def redirect_request(
        self, req: Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> None:
        """Give urllib no new request, so the redirect status reaches the caller."""


def _speaks_tls(cause: BaseException | str) -> bool:
    """Tell whether a TLS failure proves that the peer answered in TLS.

    The CLI may trust a private CA or hold a client certificate that this
    process does not, so an untrusted certificate or a TLS alert is a reply.
    A plain HTTP peer on an https URL is not: the CLI cannot use it either.

    Returns:
        True for an untrusted certificate or a TLS alert.
    """
    return isinstance(cause, ssl.SSLCertVerificationError) or (
        isinstance(cause, ssl.SSLError) and "_ALERT_" in (cause.reason or "")
    )


def _replies(address: str, proxy: str | None, timeout: float) -> bool:
    """Ask the gateway at `address` for one reply. Sends no gateway credential.

    An open port is not a reply, because a hung hub still accepts connections.
    A proxy URL that cannot be read raises `ValueError` or `InvalidURL`.

    Returns:
        True when the gateway itself answered, with any status.

    Raises:
        HTTPException: As its subclass `InvalidURL`, for an unreadable proxy URL.
    """
    scheme, _, host = address.partition("://")
    if scheme == "https":
        request = Request(f"https://{host}", method="HEAD")
    else:
        request = Request(f"http://{host}", method="HEAD")
    opener = build_opener(ProxyHandler({scheme: proxy} if proxy else {}), _NoRedirect)
    try:
        opener.open(request, timeout=timeout).close()
    except HTTPError as exc:
        # On https the proxy opens a tunnel, so the status is the hub's own.
        return proxy is None or scheme == "https" or exc.code not in _PROXY_GOT_NO_ANSWER
    except http.client.HTTPException as exc:
        if isinstance(exc, http.client.InvalidURL):
            raise
        return False
    except OSError as exc:
        return _speaks_tls(exc.reason if isinstance(exc, URLError) else exc)
    return True


def _answers(address: str, proxy: str | None, timeout: float) -> bool:
    """Run `_replies` within `timeout` seconds in total.

    A socket timeout starts again with each byte, and it does not cover the
    name lookup, so the check runs in a daemon thread that this call leaves.

    Returns:
        True for a reply in time.
    """
    result: Future[bool] = Future()

    def check() -> None:
        try:
            result.set_result(_replies(address, proxy, timeout))
        except (OSError, ValueError, http.client.InvalidURL) as exc:
            # An `OSError` here is a fault on this side, such as a bad `SSLKEYLOGFILE`.
            result.set_exception(exc)

    threading.Thread(target=check, name="gateway-check", daemon=True).start()
    try:
        return result.result(timeout)
    except TimeoutError:
        return False


def _is_http_proxy(proxy: str | None) -> bool:
    """Check for a proxy this process can use.

    Returns:
        True for `http://host` or a bare host.
    """
    scheme, separator, host = (proxy or "").partition("://")
    return scheme.lower() == "http" if separator else bool(scheme or host)


def require_reachable_gateway(
    timeout: float = PROBE_TIMEOUT_SECONDS, *, child_has_proxy: bool = True
) -> None:
    """Stop a run whose exported gateway cannot take a call.

    The check takes the way the CLI takes, so it goes through an
    exported `HTTP_PROXY` or `HTTPS_PROXY`. A SOCKS or TLS proxy, or
    `ALL_PROXY` alone, gets the URL check only. Pass `child_has_proxy=False`
    when the child does not get the proxy variables: it connects directly, so
    the check does too.

    Raises:
        GatewayUnusableError: The base URL has no `http://` or `https://`, the
            hub does not answer, or this machine cannot run the check.
    """
    if not usable_base_url(os.environ):
        message = (
            f"{BASE_URL_ENV} is not a usable URL. It must start with http:// or "
            "https:// and name a host. Write a non-ASCII host in its xn-- form."
        )
        raise GatewayUnusableError(message)
    shown = endpoint_host(os.environ)
    scheme = urlsplit(os.environ[BASE_URL_ENV].strip()).scheme
    proxies = getproxies_environment() if child_has_proxy else {}
    proxied = (scheme in proxies or "all" in proxies) and not proxy_bypass(shown)
    proxy = proxies.get(scheme) if proxied else None
    if proxied and not _is_http_proxy(proxy):
        return
    key = (f"{scheme}://{shown}", proxied)
    try:
        with _PROBE_LOCK:
            known = key in _ANSWERED
            answered = _ANSWERED[key] if known else _answers(key[0], proxy, timeout)
            _ANSWERED[key] = answered
    except (ValueError, http.client.InvalidURL):
        # The original text can quote the proxy URL, password included.
        message = f"{scheme.upper()}_PROXY is not a usable proxy URL. Use http://host:port."
        raise GatewayUnusableError(message) from None
    except OSError as exc:
        message = f"the gateway check failed on this machine: {exc}"
        raise GatewayUnusableError(message) from exc
    if not answered:
        way = f" through the proxy in {scheme.upper()}_PROXY" if proxied else ""
        hint = "add the host to NO_PROXY, " if proxied else ""
        message = (
            f"Claude gateway network error: no answer from {shown}{way} within {timeout:g}s. "
            f"Start the gateway, {hint}or unset {BASE_URL_ENV} and {AUTH_TOKEN_ENV} to use "
            "another credential."
        )
        raise GatewayUnusableError(message)
