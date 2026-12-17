"""Keep Claude Code cleanup and session writes inside a disposable profile."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

from ._cli_credential_sources import claude_disk_token

if TYPE_CHECKING:
    from collections.abc import Mapping


def _parent_home(env: Mapping[str, str]) -> Path:
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    return Path(env[key]) if env.get(key) else Path.home()


def github_mcp_config(env: Mapping[str, str]) -> Path | None:
    """Use the existing file as MCP input only. Never copy expanded PAT headers.

    Returns:
        The user configuration path if it registers github, otherwise None.
    """
    override = env.get("CLAUDE_CONFIG_DIR")
    root = Path(override) if override else _parent_home(env)
    path = root / ".claude.json"
    if not path.is_file():
        return None
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    servers = config.get("mcpServers") if isinstance(config, dict) else None
    return path.resolve() if isinstance(servers, dict) and "github" in servers else None


def claude_env(
    home: Path, source: Mapping[str, str], *, authenticate: bool = True
) -> dict[str, str]:
    """Pin every profile root before launch. Hooks do not control startup cleanup.

    Returns:
        The child environment with isolated state and optional stored login.
    """
    home = home.resolve()
    config = home / ".claude"
    config.mkdir(parents=True, exist_ok=True)
    roots = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "CLAUDE_CONFIG_DIR": str(config),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
    }
    drop = {
        "HOMEDRIVE",
        "HOMEPATH",
        "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_PLUGIN_DATA",
        "CLAUDE_CODE_TASK_LIST_ID",
        "CLAUDE_ENV_FILE",
        "CLAUDE_CODE_AUTO_MEMORY_PATH",
    }
    env = {k: v for k, v in source.items() if k.upper() not in roots and k.upper() not in drop}
    env.update(roots)
    env["DISABLE_AUTOUPDATER"] = "1"
    # Respect exported credentials. Never forward a stored login to a custom endpoint.
    auth = (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
    )
    if authenticate and not any(source.get(key) for key in auth):
        token = claude_disk_token({**source, "HOME": str(_parent_home(source))})
        if token:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    return env
