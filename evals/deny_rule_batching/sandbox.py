"""Bash sandbox policy for the deny-rule eval."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

SYSTEM_READ_PATHS = (
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/etc/ssl",
    "/etc/alternatives",
    "/etc/ld.so.cache",
)


def shell_policy(sandbox: Path, scratch: str) -> str:
    """Confine Bash while the chat client keeps its own gateway connection.

    Returns:
        The JSON settings passed to the CLI.
    """
    return json.dumps(
        {
            "disableSkillShellExecution": True,
            "permissions": {"disableBypassPermissionsMode": "disable"},
            "sandbox": {
                "enabled": True,
                "failIfUnavailable": True,
                "allowUnsandboxedCommands": False,
                "autoAllowBashIfSandboxed": True,
                "filesystem": {
                    "denyRead": ["/"],
                    "allowRead": [*SYSTEM_READ_PATHS, str(sandbox), scratch],
                },
                "network": {"allowedDomains": [], "strictAllowlist": True},
                "credentials": {
                    "envVars": [
                        {"name": name, "mode": "deny"}
                        for name in (
                            "ANTHROPIC_AUTH_TOKEN",
                            "ANTHROPIC_API_KEY",
                            "CLAUDE_CODE_OAUTH_TOKEN",
                        )
                    ]
                },
            },
        }
    )
