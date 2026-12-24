#!/usr/bin/env python3
"""Transport names for `model_watch.py` (issue #8325): the run's and the baseline's.

A live diff is a model-only change only when both ran on the same transport.

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from model_watch_values import NOT_RECORDED

if TYPE_CHECKING:
    from collections.abc import Mapping

    from model_watch_registry import JsonValue

DEFAULT_TRANSPORT = "anthropic"
#: The names that select the built-in urllib Anthropic transport. A test keeps this equal to
#: DEFAULT_ANTHROPIC_NAMES in scripts/eval/_providers.py.
DEFAULT_TRANSPORT_NAMES = frozenset(
    {"", "anthropic", "anthropic-http", "anthropic-urllib", "claude-api"}
)
TRANSPORT_CHARS = 64
KEY_NAME = "ANTHROPIC_API_KEY"


def canonical_transport(name: str) -> str:
    """Name a transport the same way for every spelling of the default.

    Returns:
        "anthropic" for the default transport, else the lowercase name.
    """
    lowered = name.strip().lower()[:TRANSPORT_CHARS]
    return DEFAULT_TRANSPORT if lowered in DEFAULT_TRANSPORT_NAMES else lowered


def run_transport(environ: Mapping[str, str]) -> str:
    """Read the run's transport from `EVAL_PROVIDER`, empty meaning the default.

    Returns:
        The canonical transport name.
    """
    return canonical_transport(environ.get("EVAL_PROVIDER", ""))


def baseline_transport(baseline: JsonValue) -> str | None:
    """Read the transport a saved baseline records in `meta.provider`.

    Returns:
        The canonical transport name, or None when the baseline records none.
    """
    meta = baseline.get("meta") if isinstance(baseline, dict) else None
    provider = meta.get("provider") if isinstance(meta, dict) else None
    match provider:
        case str() if provider.strip() and provider != NOT_RECORDED:
            return canonical_transport(provider)
        case _:
            return None


def has_api_key(environ: Mapping[str, str]) -> bool:
    """Say whether `ANTHROPIC_API_KEY` is set to a non-blank value.

    Stricter than `load_api_key` in scripts/eval/_anthropic_api.py: it does
    not read the repository root `.env`, so a key only there counts as missing.

    Returns:
        True when the environment holds a non-blank key.
    """
    return bool(environ.get(KEY_NAME, "").strip())
