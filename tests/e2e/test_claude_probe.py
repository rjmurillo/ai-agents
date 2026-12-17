"""Profile and credential selection for disposable Claude smoke runs."""

from __future__ import annotations

from pathlib import Path

from scripts.eval.claude_smoke import claude_env, github_mcp_config
from tests.require_support import require


def test_profile_overrides_windows_aliases_and_preserves_explicit_auth(tmp_path: Path) -> None:
    source = {
        "Home": "old",
        "UserProfile": "old",
        "claude_config_dir": "old",
        "AppData": "old",
        "localappdata": "old",
        "HOMEPATH": "old",
        "HOMEDRIVE": "old",
        "XDG_STATE_HOME": "old",
        "CLAUDE_CODE_SESSION_ID": "old",
        "CLAUDE_PLUGIN_DATA": "old",
        "ANTHROPIC_API_KEY": "explicit",
        "SYSTEMROOT": "system",
        "PATH": "path",
    }
    env = claude_env(tmp_path, source)
    require("old" not in env.values())
    require(env["ANTHROPIC_API_KEY"] == "explicit")
    require(env["SYSTEMROOT"] == "system" and env["PATH"] == "path")
    for key in ("APPDATA", "LOCALAPPDATA", "XDG_STATE_HOME", "CLAUDE_CONFIG_DIR"):
        require(Path(env[key]).is_relative_to(tmp_path.resolve()))
    require(source["Home"] == "old")


def test_no_disk_login_for_custom_endpoint_or_version(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    require(github_mcp_config(source) is None)
    (tmp_path / ".claude.json").mkdir()
    require(github_mcp_config(source) is None)
    (tmp_path / ".claude.json").rename(tmp_path / "not-a-file")
    (tmp_path / ".claude.json").write_text('{"mcpServers":{"other":{}}}', encoding="utf-8")
    require(github_mcp_config(source) is None)
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"test-access"}}', encoding="utf-8"
    )
    home = tmp_path / "home"
    require("CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(home, source, authenticate=False))
    source["ANTHROPIC_BASE_URL"] = "https://example.invalid"
    require("CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(home, source))
