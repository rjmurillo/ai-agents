"""Read only the Claude profile inputs that authenticated smoke checks need."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

from .eval._cli_credential_sources import claude_disk_token

if TYPE_CHECKING:
    from collections.abc import Mapping


def _parent_home(env: Mapping[str, str]) -> Path | None:
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    return Path(env[key]) if env.get(key) else None


def github_mcp_config(env: Mapping[str, str]) -> Path | None:
    """Use the existing file as MCP input only. Never copy expanded PAT headers.

    Returns:
        The user configuration path if it registers github, otherwise None.
    """
    override = env.get("CLAUDE_CONFIG_DIR")
    root = Path(override) if override else _parent_home(env)
    path = root / ".claude.json" if root else None
    if path is None or not path.is_file():
        return None
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    servers = config.get("mcpServers") if isinstance(config, dict) else None
    return path.resolve() if isinstance(servers, dict) and "github" in servers else None


def claude_access_token(source: Mapping[str, str]) -> str | None:
    """Respect explicit auth and never forward a stored login to a custom endpoint.

    Returns:
        A valid access token for the disposable child, or None.
    """
    auth = (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
    )
    if any(source.get(key) for key in auth):
        return None
    if source.get("CLAUDE_CONFIG_DIR", "").strip():
        return claude_disk_token(source)
    home = _parent_home(source)
    return claude_disk_token({**source, "HOME": str(home)}) if home else None
