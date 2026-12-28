"""The operator settings a Claude child got that can change what a run does.

A report carries the names, never the values, so two runs with different
settings can be told apart. The credential is not here: `_cli_credentials`
records its step.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["forget_settings", "recorded_settings", "remember_settings"]

#: Settings that change a Claude CLI run without changing its credential: the
#: model and thinking overrides, the request headers, the network path, and
#: `NODE_OPTIONS`, which can preload code into the CLI process. Proxy names
#: are read in both cases, as the CLI reads them.
_BEHAVIOR_SETTINGS = re.compile(
    r"ANTHROPIC_(?:MODEL|SMALL_FAST_MODEL|DEFAULT_\w+_MODEL|CUSTOM_HEADERS)"
    r"|MAX_THINKING_TOKENS|API_TIMEOUT_MS|NODE_EXTRA_CA_CERTS|NODE_OPTIONS"
    r"|NODE_TLS_REJECT_UNAUTHORIZED"
    r"|(?:HTTPS?|ALL|NO)_PROXY|(?:https?|all|no)_proxy"
)

#: The names each Claude child of this process got. Empty until one starts.
_SETTINGS: list[frozenset[str]] = []


def remember_settings(child_env: Iterable[str]) -> None:
    """Record which names of one child environment can change a run."""
    _SETTINGS.append(frozenset(filter(_BEHAVIOR_SETTINGS.fullmatch, child_env)))


def recorded_settings() -> list[str] | None:
    """List the setting names the children of this process got. Never a value.

    Returns:
        The names, sorted, or None when no child started.
    """
    return sorted(frozenset().union(*_SETTINGS)) if _SETTINGS else None


def forget_settings() -> None:
    """Drop the record, for a test that starts from a fresh process."""
    _SETTINGS.clear()
