"""Read only the Claude profile inputs that authenticated smoke checks need."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from .eval._cli_credential_sources import claude_disk_token

if TYPE_CHECKING:
    from collections.abc import Mapping

Profile = dict[str, Any]
JsonValue = Profile | list["JsonValue"] | str | int | float | bool | None


def _parent_home(env: Mapping[str, str]) -> Path | None:
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    return Path(env[key]) if env.get(key) else None


def _mapping(value: JsonValue) -> Profile:
    return value if isinstance(value, dict) else {}


def _read_config(path: Path) -> Profile:
    if not path.is_file():
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return _mapping(config)


def _github(scope: Profile) -> Profile:
    servers = _mapping(scope.get("mcpServers"))
    return _mapping(servers.get("github"))


def github_mcp_config(env: Mapping[str, str], cwd: Path) -> Profile:
    """Select a private registration only when it takes precedence over the project.

    Returns:
        The local or user server. Leave project discovery and trust to Claude.
    """
    override = env.get("CLAUDE_CONFIG_DIR")
    root = Path(override) if override else _parent_home(env)
    config = _read_config(root / ".claude.json") if root else {}
    projects = _mapping(config.get("projects"))
    checkout = cwd.resolve()
    local = projects.get(str(checkout)) or projects.get(checkout.as_posix())
    if server := _github(_mapping(local)):
        return server
    if _github(_read_config(cwd / ".mcp.json")):
        return {}
    return _github(config)


def _gateway(values: Profile) -> dict[str, str]:
    # Keep endpoint and token together. Never combine settings with shell credentials.
    url = values.get("ANTHROPIC_BASE_URL")
    token = values.get("ANTHROPIC_AUTH_TOKEN")
    if not (isinstance(url, str) and isinstance(token, str) and token.strip()):
        return {}
    try:
        endpoint = urlsplit(url)
    except ValueError:
        return {}
    local = endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    secure = endpoint.scheme == "https" or (local and endpoint.scheme == "http")
    if secure and endpoint.hostname and endpoint.username is None:
        return {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": token}
    return {}


def claude_login(source: Mapping[str, str]) -> dict[str, str]:
    """Respect explicit auth and never forward a stored login to a custom endpoint.

    Returns:
        A settings gateway pair or a valid OAuth access token for the child.
    """
    auth = (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
    )
    if any(source.get(key) for key in auth):
        return {}
    override = source.get("CLAUDE_CONFIG_DIR", "").strip()
    home = _parent_home(source)
    root = Path(override) if override else home / ".claude" if home else None
    if not root:
        return {}
    settings = _read_config(root / "settings.json")
    values = _mapping(settings.get("env"))
    if "ANTHROPIC_BASE_URL" in values:
        return _gateway(values)
    for key in ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
        value = values.get(key)
        if isinstance(value, str) and value.strip():
            return {key: value}
    token = claude_disk_token({"CLAUDE_CONFIG_DIR": str(root)})
    return {"CLAUDE_CODE_OAUTH_TOKEN": token} if token else {}
