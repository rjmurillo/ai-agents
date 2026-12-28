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
import os
import re
import ssl
import threading
from collections.abc import Mapping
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

from _cli_credentials import STEP_GATEWAY, ResolvedCredential
from _eval_errors import GatewayUnusableError

__all__ = [
    "AUTH_TOKEN_ENV",
    "BASE_URL_ENV",
    "DEFAULT_ENDPOINT_HOST",
    "endpoint_host",
    "gateway_configured",
    "gateway_preempt",
    "require_reachable_gateway",
    "url_host",
    "usable_base_url",
]

#: The gateway pair. Both reach the child together or not at all: a base URL
#: alone would send the OAuth seat token to that host.
BASE_URL_ENV = "ANTHROPIC_BASE_URL"
AUTH_TOKEN_ENV = "ANTHROPIC_AUTH_TOKEN"

#: The host a run reaches when no base URL is exported.
DEFAULT_ENDPOINT_HOST = "api.anthropic.com"

#: What `endpoint_host` returns for a base URL with no readable host.
UNPARSEABLE_HOST = "unparseable"

#: Seconds a gateway gets to answer before the run stops.
PROBE_TIMEOUT_SECONDS = 5.0

#: What a proxy sends when the host behind it does not answer.
_PROXY_GOT_NO_ANSWER = frozenset({502, 503, 504})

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


def endpoint_host(environ: Mapping[str, str]) -> str:
    """The host, with port, a `claude-cli` run reaches. Never the token or path."""
    raw = environ.get(BASE_URL_ENV, "").strip()
    return url_host(raw) if raw else DEFAULT_ENDPOINT_HOST


def url_host(raw: str) -> str:
    """The host, with port, that a URL names, for a report.

    Userinfo in the URL is dropped, so a credential embedded there is not
    recorded. An unparseable URL reads as `unparseable`, not as a default
    host, because the default would misstate where the run went.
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
    """True when the base URL starts with http(s):// and names a real host."""
    if endpoint_host(environ) == UNPARSEABLE_HOST:
        return False
    raw = environ.get(BASE_URL_ENV, "").strip()
    parts = urlsplit(raw)
    try:
        (parts.hostname or "").encode("idna")
    except UnicodeError:
        return False
    # `urlsplit` drops a tab or a newline without a word, so look at the raw text.
    return parts.scheme in ("http", "https") and re.search(r"[\s\x00-\x1f\x7f]", raw) is None


class _NoRedirect(HTTPRedirectHandler):
    """A redirect is an answer. To follow it would check another host."""

    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def _answers(address: str, proxy: str | None, timeout: float) -> bool:
    """True when the gateway at `address` replies. Sends no gateway credential.

    An open port is not a reply, because a hung hub still accepts connections.
    A failed TLS check is a reply: the CLI may trust a private CA or hold a
    client certificate that this process does not. Raises `ValueError` or
    `InvalidURL` for a proxy URL that cannot be read.
    """
    scheme = urlsplit(address).scheme
    opener = build_opener(ProxyHandler({scheme: proxy} if proxy else {}), _NoRedirect)
    try:
        opener.open(Request(address, method="HEAD"), timeout=timeout).close()
    except HTTPError as exc:
        return proxy is None or exc.code not in _PROXY_GOT_NO_ANSWER
    except http.client.InvalidURL:
        raise
    except http.client.RemoteDisconnected:
        return False
    except http.client.HTTPException:
        return True
    except OSError as exc:
        cause = exc.reason if isinstance(exc, URLError) else exc
        return isinstance(cause, ssl.SSLError) and not isinstance(cause, ssl.SSLEOFError)
    return True


def _is_http_proxy(proxy: str | None) -> bool:
    """True for a proxy this process can use: `http://host` or a bare host."""
    if proxy is None:
        return False
    scheme, separator, _ = proxy.partition("://")
    return not separator or scheme.lower() == "http"


def require_reachable_gateway(
    timeout: float = PROBE_TIMEOUT_SECONDS, *, child_has_proxy: bool = True
) -> None:
    """Raise `GatewayUnusableError` when the exported gateway cannot take a call.

    It stops a base URL with no `http://` or `https://`, and a hub that does
    not answer. The check takes the way the CLI takes, so it goes through an
    exported `HTTP_PROXY` or `HTTPS_PROXY`. A SOCKS or TLS proxy, or
    `ALL_PROXY` alone, gets the URL check only. Pass `child_has_proxy=False`
    when the child does not get the proxy variables: it connects directly, so
    the check does too.
    """
    if not usable_base_url(os.environ):
        raise GatewayUnusableError(
            f"{BASE_URL_ENV} is not a usable URL. It must start with http:// or "
            "https:// and name a host."
        )
    shown = endpoint_host(os.environ)
    parts = urlsplit(os.environ[BASE_URL_ENV].strip())
    scheme, host = parts.scheme, parts.hostname or ""
    proxies = getproxies_environment() if child_has_proxy else {}
    proxied = (scheme in proxies or "all" in proxies) and not proxy_bypass(shown)
    proxy = proxies.get(scheme) if proxied else None
    if proxied and not _is_http_proxy(proxy):
        return
    # HTTP needs the DNS form of the host. Without the port: IDNA reads it as
    # part of the last label.
    dns_shown = shown.replace(host, host.encode("idna").decode("ascii"), 1)
    key = (f"{scheme}://{dns_shown}", proxied)
    try:
        with _PROBE_LOCK:
            if key not in _ANSWERED:
                _ANSWERED[key] = _answers(key[0], proxy, timeout)
            answered = _ANSWERED[key]
    except (ValueError, http.client.InvalidURL):
        # The original text can quote the proxy URL, password included.
        raise GatewayUnusableError(
            f"{scheme.upper()}_PROXY is not a usable proxy URL. Use http://host:port."
        ) from None
    if not answered:
        way = f" through the proxy in {scheme.upper()}_PROXY" if proxied else ""
        hint = "add the host to NO_PROXY, " if proxied else ""
        raise GatewayUnusableError(
            f"Claude gateway network error: no answer from {shown}{way} within {timeout:g}s. "
            f"Start the gateway, {hint}or unset {BASE_URL_ENV} and {AUTH_TOKEN_ENV} to use "
            "another credential."
        )
