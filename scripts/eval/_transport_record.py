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

from _billing_matrix import PAYER_GATEWAY, cell_for_provider
from _claude_gateway import DEFAULT_ENDPOINT_HOST, endpoint_host, gateway_configured, url_host
from _cli_credentials import STEP_GATEWAY, recorded_settings, recorded_steps
from _http_providers import OPENAI_API_BASE_URL
from _providers import COPILOT_API_BASE_URL_ENV, is_default_anthropic

__all__ = ["reported_transport", "transport_line", "transport_record"]

#: The variable that names the endpoint of each OpenAI-compatible cell, and the
#: URL its factory in `_providers` uses without one. `copilot-api` has none.
_BASE_URL_CELLS = {
    "openai": ("OPENAI_BASE_URL", OPENAI_API_BASE_URL),
    "copilot-api": (COPILOT_API_BASE_URL_ENV, ""),
}


def transport_record(
    environ: dict[str, str] | None = None, *, provider: str | None = None
) -> dict[str, object]:
    """Which cell, credential step, and endpoint host a run used. Never a token.

    Both variants and the judge run on this one transport (ADR-058), so one
    record covers the run. `payer` is the cell's payer, except that a
    `gateway` run reads `gateway`: the gateway at `endpoint_host` decides who
    pays, so the run is not claimed as a direct one. Off the gateway step the
    `claude-cli` child gets no base URL, so its host is the default.
    `endpoint_host` is None where the record cannot tell where the transport
    sends requests. `inherited_settings` is None when no Claude child started.

    `provider` names the transport for a runner that does not select one
    through `EVAL_PROVIDER`, such as the skill harness.
    """
    env = dict(os.environ) if environ is None else environ
    selected = (provider or env.get("EVAL_PROVIDER", "")).strip().lower()
    cell = cell_for_provider(selected or "anthropic")
    steps = recorded_steps(cell.provider if cell is not None else None)
    claude_cli = cell is not None and cell.provider == "claude-cli"
    # Before any call resolves a step, an exported pair still means the run
    # would go through the gateway, so a failure-path record says so too.
    gateway = claude_cli and (STEP_GATEWAY in steps or (not steps and gateway_configured(env)))
    host: str | None = None
    if gateway:
        host = endpoint_host(env)
    elif claude_cli:
        host = DEFAULT_ENDPOINT_HOST
    elif cell is not None and cell.provider == "anthropic" and is_default_anthropic(selected):
        # The urllib claude/api transport posts to this host whatever
        # ANTHROPIC_BASE_URL says (`_anthropic_api.py`).
        host = DEFAULT_ENDPOINT_HOST
    elif cell is not None and cell.provider in _BASE_URL_CELLS:
        name, default = _BASE_URL_CELLS[cell.provider]
        url = env.get(name, "").strip() or default
        host = url_host(url) if url else None
    payer = PAYER_GATEWAY if gateway else (cell.payer if cell is not None else None)
    return {
        "provider": cell.provider if cell is not None else selected or None,
        "harness": cell.harness if cell is not None else None,
        "payer": payer,
        "credential_steps": steps,
        "endpoint_host": host,
        "inherited_settings": recorded_settings() if claude_cli else None,
    }


def transport_line(transport: dict[str, object]) -> str:
    """One stderr line: the transport, its host, its credential step, and its settings."""
    steps = transport.get("credential_steps")
    step_text = ", ".join(str(step) for step in steps) if isinstance(steps, list) else ""
    host = transport.get("endpoint_host") or "host not recorded"
    line = f"{transport.get('provider')} via {host} (credential: {step_text or 'not recorded'})"
    settings = transport.get("inherited_settings")
    if isinstance(settings, list) and settings:
        line += f"; inherited settings: {', '.join(str(name) for name in settings)}"
    return line


def reported_transport(
    *, provider: str | None = None, calls: int | None = None
) -> dict[str, object] | None:
    """The record for a result file, printed on stderr too. Call it after the run.

    Pass `calls` where a run can finish without a model call, such as a rescore
    or a full resume. Zero calls used no transport, so the result is None: the
    environment of this process says nothing about who produced the stored rows.
    """
    if calls == 0:
        return None
    transport = transport_record(provider=provider)
    print(f"  Transport: {transport_line(transport)}", file=sys.stderr)
    return transport
