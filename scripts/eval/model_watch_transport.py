#!/usr/bin/env python3
"""Transport names for `model_watch.py` (issue #8325): the run's and the baseline's.

A live diff is a model-only change only when both ran on the same transport.

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import TYPE_CHECKING

from model_watch_values import NOT_RECORDED

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from model_watch_registry import JsonValue

DEFAULT_TRANSPORT = "anthropic"
#: The names that select the built-in urllib Anthropic transport. A test keeps this equal to
#: DEFAULT_ANTHROPIC_NAMES in scripts/eval/_providers.py.
DEFAULT_TRANSPORT_NAMES = frozenset(
    {"", "anthropic", "anthropic-http", "anthropic-urllib", "claude-api"}
)
TRANSPORT_CHARS = 64
#: The transport's own dotenv parser, reused so both read a value the same way. Loaded by name
#: because the module is private to scripts/eval.
_parse_dotenv: Callable[[str, tuple[str, ...]], dict[str, str]] = importlib.import_module(
    "_cli_credentials"
).parse_dotenv
KEY_NAME = "ANTHROPIC_API_KEY"
#: The only `.env` the default transport reads: the repository root's, per `load_api_key` in
#: scripts/eval/_anthropic_api.py. A test pins `has_api_key` to that function.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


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


def has_api_key(environ: Mapping[str, str], env_file: Path | None = None) -> bool:
    """Say whether the default transport would find an API key.

    Mirrors `load_api_key` in scripts/eval/_anthropic_api.py: a non-empty
    `ANTHROPIC_API_KEY` in the environment, else a non-empty value in the
    repository root's `.env`, which is skipped when it is a symlink or absent.
    Stricter than the original: an unreadable `.env` counts as no key, so the
    gate defers instead of raising.

    Returns:
        True when a key is found.
    """
    return bool(environ.get(KEY_NAME, "").strip()) or _dotenv_has_key(env_file or ENV_FILE)


def _dotenv_has_key(path: Path) -> bool:
    if path.is_symlink() or not path.exists():
        return False
    try:
        return KEY_NAME in _parse_dotenv(path.read_text(encoding="utf-8"), (KEY_NAME,))
    except (OSError, UnicodeDecodeError):
        return False
