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
import socket
from collections.abc import Mapping
from urllib.parse import urlsplit
from urllib.request import getproxies_environment, proxy_bypass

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

#: Hosts that answered in this process. A run asks each one once.
_REACHED: set[str] = set()


def gateway_configured(environ: Mapping[str, str]) -> bool:
    """True when both halves of the gateway pair are set and non-blank."""
    return bool(environ.get(BASE_URL_ENV, "").strip()) and bool(
        environ.get(AUTH_TOKEN_ENV, "").strip()
    )


def gateway_preempt(environ: Mapping[str, str]) -> ResolvedCredential | None:
    """The `preempt` source for the Claude credential spec. Carries no secret."""
    return ResolvedCredential(STEP_GATEWAY) if gateway_configured(environ) else None


def endpoint_host(environ: Mapping[str, str]) -> str:
    """The host, with port, a `claude-cli` run reaches. Never the token or path.

    Userinfo in the URL is dropped, so a credential embedded there is not
    recorded. An unparseable base URL reads as `unparseable`, not as the
    default host, because the default would misstate where the run went.
    """
    raw = environ.get(BASE_URL_ENV, "").strip()
    if not raw:
        return DEFAULT_ENDPOINT_HOST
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


def _answers(scheme: str, host: str, port: int | None, timeout: float) -> bool:
    """True when something at the address answers. Sends no credential.

    Over plain HTTP any reply counts, because a hung hub still accepts the
    connection. Over TLS an open port counts: the CLI may trust a private CA
    that Python does not, so a handshake here could refuse a working gateway.
    """
    try:
        if scheme == "https":
            socket.create_connection((host, port or 443), timeout=timeout).close()
            return True
        connection = http.client.HTTPConnection(host, port or 80, timeout=timeout)
        try:
            connection.request("HEAD", "/")
            connection.getresponse()
        finally:
            connection.close()
    except http.client.HTTPException:
        return True
    except OSError:
        return False
    return True


def require_reachable_gateway(timeout: float = PROBE_TIMEOUT_SECONDS) -> None:
    """Raise `GatewayUnusableError` when the exported gateway cannot take a call.

    It stops a base URL with no `http://` or `https://`, and a hub that does
    not answer. Behind a proxy it checks only the URL: the CLI goes through the
    proxy, so a direct connection from here proves nothing.
    """
    shown = endpoint_host(os.environ)
    if shown in _REACHED:
        return
    parts = (
        urlsplit(os.environ.get(BASE_URL_ENV, "").strip()) if shown != UNPARSEABLE_HOST else None
    )
    if parts is None or parts.hostname is None or parts.scheme not in ("http", "https"):
        raise GatewayUnusableError(
            f"{BASE_URL_ENV} is not a usable URL. It must start with http:// or "
            "https:// and name a host."
        )
    proxies = getproxies_environment()
    proxied = parts.scheme in proxies or "all" in proxies
    if not (proxied and not proxy_bypass(shown)) and not _answers(
        parts.scheme, parts.hostname, parts.port, timeout
    ):
        raise GatewayUnusableError(
            f"Claude gateway network error: no answer from {shown} within {timeout:g}s. "
            f"Start the gateway, or unset {BASE_URL_ENV} and {AUTH_TOKEN_ENV} to use "
            "another credential."
        )
    _REACHED.add(shown)
