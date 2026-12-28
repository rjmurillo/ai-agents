"""The host an eval transport sends its requests to, for reports.

A report carries a host and its port. It never carries a token, userinfo, or a
URL path.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import _eval_api_adapter_constants as constants

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "DEFAULT_ENDPOINT_HOST",
    "UNPARSEABLE_HOST",
    "base_url_cell_host",
    "url_host",
]

#: The host an Anthropic run reaches when no gateway carries it.
DEFAULT_ENDPOINT_HOST = "api.anthropic.com"

#: What a report says for a URL with no readable host.
UNPARSEABLE_HOST = "unparseable"

#: The variable that names the endpoint of each OpenAI-compatible cell, and the
#: URL its factory in `_providers` uses without one. `copilot-api` has none.
_BASE_URL_CELLS = {
    "openai": ("OPENAI_BASE_URL", constants.OPENAI_API_BASE_URL),
    "copilot-api": (constants.COPILOT_API_BASE_URL_ENV, ""),
}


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


def base_url_cell_host(provider: str, environ: Mapping[str, str]) -> str | None:
    """Name the host of a cell whose base URL one variable sets.

    Returns:
        The host, or None for a cell with no such variable or no URL.
    """
    name, default = _BASE_URL_CELLS.get(provider, ("", ""))
    url = environ.get(name, "").strip() or default
    return url_host(url) if url else None
