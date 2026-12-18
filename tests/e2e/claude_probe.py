"""Keep Claude Code cleanup and session writes inside a disposable profile."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.claude_profile import claude_login

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scripts.claude_profile import Profile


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
    # A project MCP server (Serena) opens its dashboard with the default browser.
    # That browser starts outside the CLI's session and writes into this HOME, so
    # cleanup fails (issue #8213). `true` turns the open into a no-op.
    env["BROWSER"] = "true"
    if authenticate:
        env.update(claude_login(source))
    return env


def _valid_server_fields(server: Profile) -> bool:
    args = server.get("args")
    mappings = [server[key] for key in ("env", "headers") if key in server]
    return (
        (
            "args" not in server
            or (isinstance(args, list) and all(isinstance(arg, str) for arg in args))
        )
        and all(isinstance(server[key], str) for key in ("command", "url") if key in server)
        and all(
            isinstance(mapping, dict) and all(isinstance(v, str) for v in mapping.values())
            for mapping in mappings
        )
    )


def github_mcp_file(
    server: Profile, source: Mapping[str, str], child: dict[str, str]
) -> Path | None:
    """Use Claude's variable expansion to keep literal credentials out of files and argv.

    Returns:
        A config with only the selected server and references to child variables.

    Raises:
        ValueError: The transport or a server field is invalid.
    """
    if not server:
        return None
    # Resolve private server paths against the registering profile. Claude keeps
    # the disposable roots even when a server command refers to the original HOME.
    values: dict[str, str] = {}

    def reference(value: str) -> str:
        name = f"SMOKE_GITHUB_MCP_{len(values)}"
        values[name] = re.sub(
            r"\$\{(\w+)(?::-([^}]*))?\}",
            lambda m: source.get(m[1], m[2] or ""),
            value,
        )
        return "${" + name + "}"

    kind = server.get("type", "stdio")
    if not isinstance(kind, str) or kind not in {"stdio", "http", "sse"}:
        message = "Unsupported GitHub MCP transport"
        raise ValueError(message)
    if not _valid_server_fields(server):
        message = "Invalid GitHub MCP server fields"
        raise ValueError(message)
    config: Profile = {
        "type": kind,
        **{key: reference(server[key]) for key in ("command", "url") if key in server},
        **{
            key: {k: reference(v) for k, v in server[key].items()}
            for key in ("env", "headers")
            if key in server
        },
    }
    if "args" in server:
        config["args"] = [reference(arg) for arg in server["args"]]
    child.update(values)
    path = Path(child["CLAUDE_CONFIG_DIR"]) / "github.json"
    path.write_text(json.dumps({"mcpServers": {"github": config}}), encoding="utf-8")
    return path
