"""Keep Claude Code cleanup and session writes inside a disposable profile."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.claude_profile import claude_access_token

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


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
    if authenticate:
        token = claude_access_token(source)
        if token:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    return env
