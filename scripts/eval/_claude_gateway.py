"""The Claude gateway pair: `ANTHROPIC_BASE_URL` plus `ANTHROPIC_AUTH_TOKEN`.

A gateway, such as a local CLIProxy hub, takes both. Claude Code ranks the
auth token above `CLAUDE_CODE_OAUTH_TOKEN`, so when both are exported the
gateway is what authenticates. `_claude_cli` resolves it first through
`gateway_preempt` and records the step as `gateway`. `endpoint_host` names the
host a run reached, for reports. Nothing here returns the token.
`gateway_check` stops a run on a gateway that does not answer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from _cli_credentials import STEP_GATEWAY, ResolvedCredential
from eval_transport.endpoint_hosts import DEFAULT_ENDPOINT_HOST, url_host

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "AUTH_TOKEN_ENV",
    "BASE_URL_ENV",
    "GATEWAY_ONLY_ENV",
    "endpoint_host",
    "gateway_configured",
    "gateway_preempt",
]

#: The gateway pair. Both reach the child together or not at all: a base URL
#: alone would send the OAuth seat token to that host.
BASE_URL_ENV = "ANTHROPIC_BASE_URL"
AUTH_TOKEN_ENV = "ANTHROPIC_AUTH_TOKEN"

#: Names that may carry a credential other than the one a non-gateway step
#: records. They reach a Claude child only on the `gateway` step.
GATEWAY_ONLY_ENV = frozenset({BASE_URL_ENV, AUTH_TOKEN_ENV, "ANTHROPIC_CUSTOM_HEADERS"})


def gateway_configured(environ: Mapping[str, str]) -> bool:
    """True when both halves of the gateway pair are set and non-blank."""
    return bool(environ.get(BASE_URL_ENV, "").strip()) and bool(
        environ.get(AUTH_TOKEN_ENV, "").strip()
    )


def gateway_preempt(environ: Mapping[str, str]) -> ResolvedCredential | None:
    """The `preempt` source for the Claude credential spec. Carries no secret."""
    return ResolvedCredential(STEP_GATEWAY) if gateway_configured(environ) else None


def endpoint_host(environ: Mapping[str, str]) -> str:
    """Name the endpoint a `claude-cli` run reaches. Never the token or path.

    Returns:
        The host, with its port when the URL names one.
    """
    raw = environ.get(BASE_URL_ENV, "").strip()
    # `eval_transport` resolves to Any under mypy, so the type is pinned here.
    host: str = url_host(raw) if raw else DEFAULT_ENDPOINT_HOST
    return host
