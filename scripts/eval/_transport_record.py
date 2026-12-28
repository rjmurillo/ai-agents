"""Which transport an eval run used: cell, payer, credential step, endpoint host.

A runner writes this record next to its scores, so a run through a gateway
is never read back as a direct subscription or API run. It carries the
host only, never a token, userinfo, or URL path. `inherited_settings` carries
the names of the settings that can change a Claude run, never their values.
Compare two runs only when their cell and their `payer` both match.
"""

from __future__ import annotations

import os
import sys
from typing import NotRequired, TypedDict

import _billing_matrix as billing
import _claude_gateway as gateway
import _cli_credentials as credentials
import _eval_api_adapter_constants as constants

__all__ = ["TransportRecord", "reported_transport", "transport_line", "transport_record"]

#: The variable that names the endpoint of each OpenAI-compatible cell, and the
#: URL its factory in `_providers` uses without one. `copilot-api` has none.
_BASE_URL_CELLS = {
    "openai": ("OPENAI_BASE_URL", constants.OPENAI_API_BASE_URL),
    "copilot-api": (constants.COPILOT_API_BASE_URL_ENV, ""),
}


class TransportRecord(TypedDict):
    """The `transport` block of a result file. Names and hosts, never a token."""

    provider: str | None
    harness: str | None
    payer: str | None
    credential_steps: list[str]
    endpoint_host: str | None
    inherited_settings: list[str] | None
    #: Rows a `--resume` read back. This transport did not produce them.
    resumed_records: NotRequired[int]


def transport_record(
    environ: dict[str, str] | None = None, *, provider: str | None = None
) -> TransportRecord:
    """Name the cell, credential step, and endpoint host a run used. Never a token.

    Both variants and the judge run on this one transport (ADR-058), so one
    record covers the run. `payer` is the cell's payer, except that a
    `gateway` run reads `gateway`: the gateway at `endpoint_host` decides who
    pays, so the run is not claimed as a direct one. Off the gateway step the
    `claude-cli` child gets no base URL, so its host is the default.
    `endpoint_host` is None where the record cannot tell where the transport
    sends requests. `inherited_settings` is None when no Claude child started.

    `provider` names the transport for a runner that does not select one
    through `EVAL_PROVIDER`, such as the skill harness.

    Returns:
        The record, with None for each field the run cannot tell.
    """
    env = dict(os.environ) if environ is None else environ
    selected = (provider or env.get("EVAL_PROVIDER", "")).strip().lower()
    cell = billing.cell_for_provider(selected or "anthropic")
    steps = credentials.recorded_steps(cell.provider if cell is not None else None)
    claude_cli = cell is not None and cell.provider == "claude-cli"
    # Before any call resolves a step, an exported pair still means the run
    # would go through the gateway, so a failure-path record says so too.
    via_gateway = claude_cli and (
        credentials.STEP_GATEWAY in steps or (not steps and gateway.gateway_configured(env))
    )
    host: str | None = None
    if via_gateway:
        host = gateway.endpoint_host(env)
    elif claude_cli:
        host = gateway.DEFAULT_ENDPOINT_HOST
    elif (
        cell is not None and cell.provider == "anthropic" and billing.is_default_anthropic(selected)
    ):
        # The urllib claude/api transport posts to this host whatever
        # ANTHROPIC_BASE_URL says (`_anthropic_api.py`).
        host = gateway.DEFAULT_ENDPOINT_HOST
    elif cell is not None and cell.provider in _BASE_URL_CELLS:
        name, default = _BASE_URL_CELLS[cell.provider]
        url = env.get(name, "").strip() or default
        host = gateway.url_host(url) if url else None
    payer = billing.PAYER_GATEWAY if via_gateway else (cell.payer if cell is not None else None)
    return {
        "provider": cell.provider if cell is not None else selected or None,
        "harness": cell.harness if cell is not None else None,
        "payer": payer,
        "credential_steps": steps,
        "endpoint_host": host,
        "inherited_settings": credentials.recorded_settings() if claude_cli else None,
    }


def transport_line(transport: TransportRecord) -> str:
    """Write the record as one line for stderr.

    Returns:
        The transport, its host, its credential step, and its settings.
    """
    steps = ", ".join(transport["credential_steps"]) or "not recorded"
    host = transport["endpoint_host"] or "host not recorded"
    line = f"{transport['provider']} via {host} (credential: {steps})"
    settings = ", ".join(transport["inherited_settings"] or [])
    return f"{line}; inherited settings: {settings}" if settings else line


def reported_transport(
    *, provider: str | None = None, calls: int | None = None
) -> TransportRecord | None:
    """Build the record for a result file and print it on stderr. Call it after the run.

    Pass `calls` where a run can finish without a model call, such as a rescore
    or a full resume. Zero calls used no transport, so the result is None: the
    environment of this process says nothing about who produced the stored rows.

    Returns:
        The record, or None when the run made no call.
    """
    if calls == 0:
        return None
    transport = transport_record(provider=provider)
    print(f"  Transport: {transport_line(transport)}", file=sys.stderr)
    return transport
