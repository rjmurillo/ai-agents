"""Profile and credential selection for disposable Claude smoke runs."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from scripts.claude_profile import github_mcp_config
from tests.e2e.claude_probe import claude_env
from tests.lib.expectations import expect, expect_equal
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
    expect_equal(source["Home"], "old")


def test_absent_or_unrelated_mcp_config(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    expect_equal(github_mcp_config(source), None)
    (tmp_path / ".claude.json").mkdir()
    expect_equal(github_mcp_config(source), None)
    (tmp_path / ".claude.json").rename(tmp_path / "not-a-file")
    (tmp_path / ".claude.json").write_text('{"mcpServers":{"other":{}}}', encoding="utf-8")
    expect_equal(github_mcp_config(source), None)
    with patch.object(Path, "read_text", side_effect=FileNotFoundError):
        expect_equal(github_mcp_config(source), None)


def test_no_disk_login_for_custom_endpoint_or_version(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"test-access"}}', encoding="utf-8"
    )
    home = tmp_path / "home"
    version_env = claude_env(home, source, authenticate=False)
    expect("CLAUDE_CODE_OAUTH_TOKEN" not in version_env, "version probe borrowed a login")
    source["ANTHROPIC_BASE_URL"] = "https://example.invalid"
    gateway_env = claude_env(home, source)
    expect("CLAUDE_CODE_OAUTH_TOKEN" not in gateway_env, "custom endpoint received a login")


def test_mocked_launches_have_no_parent_login(tmp_path: Path) -> None:
    expect_equal(os.environ.get("CLAUDE_CONFIG_DIR"), str(tmp_path / "mock-claude"))
    expect_equal(github_mcp_config({}), None)
    require("CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(tmp_path / "home", {}))


def test_expired_login_stays_out_of_the_child(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"expired","expiresAt":1}}', encoding="utf-8"
    )
    env = claude_env(tmp_path / "home", source)
    expect_equal(env.get("CLAUDE_CODE_OAUTH_TOKEN"), None)
