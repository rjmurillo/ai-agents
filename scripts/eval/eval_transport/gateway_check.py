"""Check that the Claude gateway answers, before a run spends the CLI timeout on it.

`require_reachable_gateway` stops a run on a hub that is down. The cause goes to
stderr once per process at the place that finds it, because many runners store
a failed call as a row and print a count only. Nothing here reads the token
or sends it anywhere.
"""

from __future__ import annotations

import http.client
import os
import re
import socket
import ssl
import sys
import threading
from concurrent.futures import Future
from typing import IO, TYPE_CHECKING, override
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
    getproxies_environment,
    proxy_bypass,
)

from _claude_gateway import AUTH_TOKEN_ENV, BASE_URL_ENV, endpoint_host, gateway_configured

from eval_transport.endpoint_hosts import UNPARSEABLE_HOST

if TYPE_CHECKING:
    from collections.abc import Mapping
    from http.client import HTTPMessage

__all__ = [
    "GatewayUnusableError",
    "base_url_problem",
    "print_cause_once",
    "require_reachable_gateway",
    "usable_base_url",
]

#: Seconds a gateway gets to answer before the run stops. A hub on this machine
#: or its network answers in well under one second, so this leaves room for a
#: slow name lookup and still stops a dead run quickly.
PROBE_TIMEOUT_SECONDS = 5.0

#: What a proxy sends when it refuses the call or the host behind it is silent.
_PROXY_GOT_NO_ANSWER = frozenset({407, 502, 503, 504})

#: What the operator reads when the base URL itself is wrong.
_UNUSABLE_URL = (
    f"{BASE_URL_ENV} is not a usable URL. It must start with http:// or "
    "https:// and name a host. Write a non-ASCII host in its xn-- form."
)

#: What stopped each base URL in this process, directly or through the proxy,
#: with None for one that answered. A run asks each one once, so a hung hub
#: costs one timeout and not one per call.
_FAULTS: dict[tuple[str, bool], str | None] = {}

#: The messages this process printed.
_PRINTED: set[str] = set()
_PRINT_LOCK = threading.Lock()
_PROBE_LOCK = threading.Lock()


class GatewayUnusableError(RuntimeError):
    """The Claude gateway cannot carry this run: half a pair, a bad URL, or no answer.

    The cause is the operator's setup, so the same call fails the same way. A
    retry loop reads this type as not transient. The message names the
    variables and the host, never a token.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)


def print_cause_once(message: str) -> None:
    """Put the cause of a gateway failure on stderr, once per process."""
    with _PRINT_LOCK:
        first = message not in _PRINTED
        _PRINTED.add(message)
    if first:
        print(f"ERROR: {message}", file=sys.stderr)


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


def base_url_problem(environ: Mapping[str, str]) -> str | None:
    """Find a gateway setting that no run can use, without a call to the gateway.

    A runner asks this before its first call, so that it can exit 2 (config). A
    gateway that does not answer is an external failure, exit 3.

    Returns:
        The message for the operator, or None when the URL is usable or the pair is not set.
    """
    if not gateway_configured(environ) or usable_base_url(environ):
        return None
    return _UNUSABLE_URL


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


def _fault_name(cause: BaseException | str) -> str:
    """Name a connection fault in fixed words.

    The text of the exception can quote a proxy URL, password included, so
    only its type and the status of a refused tunnel are read.

    Returns:
        A few words for the error message.
    """
    kinds: tuple[tuple[type[BaseException], str], ...] = (
        (http.client.RemoteDisconnected, "it closed the connection without a reply"),
        (http.client.HTTPException, "its reply was not HTTP"),
        (ConnectionRefusedError, "connection refused"),
        (socket.gaierror, "unknown host name"),
        (TimeoutError, "it sent no full reply"),
        (ssl.SSLError, "the TLS handshake failed"),
    )
    tunnel = re.match(r"Tunnel connection failed: (\d{3})\b", str(cause))
    if tunnel:
        return f"the proxy sent HTTP {tunnel[1]}"
    return next((name for kind, name in kinds if isinstance(cause, kind)), "connection failed")


def _ask(address: str, proxy: str | None, timeout: float) -> str | None:
    """Ask the gateway at `address` for one reply. Sends no gateway credential.

    An open port is not a reply, because a hung hub still accepts connections.
    A proxy URL that cannot be read raises `ValueError` or `InvalidURL`. A
    reverse proxy in front of the gateway is the gateway here: its 502 is a
    reply, and the CLI reports what follows.

    Returns:
        None when the gateway itself answered, with any status, else the fault.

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
        silent = proxy and scheme == "http" and exc.code in _PROXY_GOT_NO_ANSWER
        return f"the proxy sent HTTP {exc.code}" if silent else None
    except http.client.HTTPException as exc:
        if isinstance(exc, http.client.InvalidURL):
            raise
        return _fault_name(exc)
    except OSError as exc:
        cause = exc.reason if isinstance(exc, URLError) else exc
        return None if _speaks_tls(cause) else _fault_name(cause)
    else:
        return None


def _fault(address: str, proxy: str | None, timeout: float) -> str | None:
    """Run `_ask` within `timeout` seconds in total.

    A socket timeout starts again with each byte, and it does not cover the
    name lookup, so the check runs in a daemon thread that this call leaves.

    Returns:
        None for a reply in time, else what stopped it.
    """
    result: Future[str | None] = Future()

    def check() -> None:
        try:
            result.set_result(_ask(address, proxy, timeout))
        except (OSError, ValueError, http.client.InvalidURL) as exc:
            # An `OSError` here is a fault on this side, such as a bad `SSLKEYLOGFILE`.
            result.set_exception(exc)

    threading.Thread(target=check, name="gateway-check", daemon=True).start()
    try:
        return result.result(timeout)
    except TimeoutError:
        return "it sent no full reply"


def _is_http_proxy(proxy: str | None) -> bool:
    """Check for a proxy this process can use.

    Returns:
        True for `http://host` or a bare host.
    """
    scheme, separator, host = (proxy or "").partition("://")
    return scheme.lower() == "http" if separator else bool(scheme or host)


def _gateway_problem(timeout: float, *, child_has_proxy: bool) -> str | None:
    """Look for what stops a call to the exported gateway.

    Returns:
        The message for the operator, or None when the gateway can take a call.
    """
    if not usable_base_url(os.environ):
        return _UNUSABLE_URL
    shown = endpoint_host(os.environ)
    scheme = urlsplit(os.environ[BASE_URL_ENV].strip()).scheme
    proxies = getproxies_environment() if child_has_proxy else {}
    proxied = (scheme in proxies or "all" in proxies) and not proxy_bypass(shown)
    proxy = proxies.get(scheme) if proxied else None
    if proxied and not _is_http_proxy(proxy):
        return None
    key = (f"{scheme}://{shown}", proxied)
    try:
        with _PROBE_LOCK:
            known = key in _FAULTS
            fault = _FAULTS[key] if known else _fault(key[0], proxy, timeout)
            _FAULTS[key] = fault
    except (ValueError, http.client.InvalidURL):
        # The original text can quote the proxy URL, password included.
        return f"{scheme.upper()}_PROXY is not a usable proxy URL. Use http://host:port."
    except OSError as exc:
        return f"the gateway check failed on this machine: {exc}"
    way = f" through the proxy in {scheme.upper()}_PROXY" if proxied else ""
    hint = "add the host to NO_PROXY, " if proxied else ""
    return fault and (
        f"Claude gateway network error: no answer from {shown}{way} within {timeout:g}s "
        f"({fault}). Start the gateway, {hint}or unset {BASE_URL_ENV} and "
        f"{AUTH_TOKEN_ENV} to use another credential."
    )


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
    problem = _gateway_problem(timeout, child_has_proxy=child_has_proxy)
    if problem:
        print_cause_once(problem)
        raise GatewayUnusableError(problem)
