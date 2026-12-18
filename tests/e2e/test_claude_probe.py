"""Profile and credential selection for disposable Claude smoke runs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from scripts.claude_profile import claude_login, github_mcp_config
from tests.e2e.claude_probe import claude_env, github_mcp_file
from tests.lib.expectations import expect, expect_equal
from tests.require_support import require

if TYPE_CHECKING:
    from scripts.claude_profile import Profile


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


def test_disposable_profile_never_opens_a_browser(tmp_path: Path) -> None:
    """A project MCP server opens its dashboard with $BROWSER (issue #8213).

    A real browser starts outside the CLI's session, writes into the disposable
    HOME after the CLI exits, and breaks the temporary directory's cleanup.
    """
    env = claude_env(tmp_path, {"BROWSER": "firefox", "PATH": "path"}, authenticate=False)
    expect_equal(env["BROWSER"], "true")


def test_absent_or_unrelated_mcp_config(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    expect_equal(github_mcp_config(source, tmp_path), {})
    (tmp_path / ".claude.json").mkdir()
    expect_equal(github_mcp_config(source, tmp_path), {})
    (tmp_path / ".claude.json").rename(tmp_path / "not-a-file")
    (tmp_path / ".claude.json").write_text('{"mcpServers":{"other":{}}}', encoding="utf-8")
    expect_equal(github_mcp_config(source, tmp_path), {})
    with patch.object(Path, "read_text", side_effect=FileNotFoundError):
        expect_equal(github_mcp_config(source, tmp_path), {})


@pytest.mark.parametrize("data", [b"{", b"\xff", b"[]", b'{"projects":1,"mcpServers":"bad"}'])
def test_invalid_mcp_config_is_unavailable(tmp_path: Path, data: bytes) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    (tmp_path / ".claude.json").write_bytes(data)
    expect_equal(github_mcp_config(source, tmp_path), {})
    with patch.object(Path, "read_text", side_effect=PermissionError):
        expect_equal(github_mcp_config(source, tmp_path), {})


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
    expect_equal(github_mcp_config({}, tmp_path), {})
    require("CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(tmp_path / "home", {}))


def test_expired_login_stays_out_of_the_child(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"expired","expiresAt":1}}', encoding="utf-8"
    )
    env = claude_env(tmp_path / "home", source)
    expect_equal(env.get("CLAUDE_CODE_OAUTH_TOKEN"), None)


def test_gateway_login_uses_only_the_pair_from_settings(tmp_path: Path) -> None:
    pair = {"ANTHROPIC_BASE_URL": "https://gateway.invalid", "ANTHROPIC_AUTH_TOKEN": "test-auth"}
    settings = {"env": {**pair, "HOME": "outside"}, "hooks": {"Stop": []}}
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    expect_equal(claude_login(source), pair)
    child = claude_env(tmp_path / "child", source)
    expect_equal(child["ANTHROPIC_AUTH_TOKEN"], "test-auth")
    expect_equal(child["HOME"], str((tmp_path / "child").resolve()))
    expect(not (Path(child["CLAUDE_CONFIG_DIR"]) / "settings.json").exists(), "copied settings")
    expect_equal(claude_login({**source, "ANTHROPIC_API_KEY": "explicit"}), {})


@pytest.mark.parametrize(
    ("url", "token"),
    [
        ("https://gateway.invalid", ""),
        ("http://gateway.invalid", "test-auth"),
        ("https://user@gateway.invalid", "test-auth"),
        ("https://[broken", "test-auth"),
        ("", "test-auth"),
    ],
)
def test_invalid_gateway_never_borrows_oauth(tmp_path: Path, url: str, token: str) -> None:
    values = {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": token}
    (tmp_path / "settings.json").write_text(json.dumps({"env": values}), encoding="utf-8")
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"test-access"}}', encoding="utf-8"
    )
    expect_equal(claude_login({"CLAUDE_CONFIG_DIR": str(tmp_path)}), {})


def test_settings_key_without_gateway(tmp_path: Path) -> None:
    values = {"ANTHROPIC_API_KEY": "test-api"}
    (tmp_path / "settings.json").write_text(json.dumps({"env": values}), encoding="utf-8")
    expect_equal(claude_login({"CLAUDE_CONFIG_DIR": str(tmp_path)}), values)


def test_github_scope_precedence(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    user = {"mcpServers": {"github": {"command": "user"}}}
    project = {"mcpServers": {"github": {"command": "project"}}}
    local = {"mcpServers": {"github": {"command": "local"}}}
    config = tmp_path / ".claude.json"
    config.write_text(json.dumps(user), encoding="utf-8")
    expect_equal(github_mcp_config(source, tmp_path), {"command": "user"})
    (tmp_path / ".mcp.json").write_text(json.dumps(project), encoding="utf-8")
    expect_equal(github_mcp_config(source, tmp_path), {})
    projects = {tmp_path.resolve().as_posix(): local}
    for default in (user, {}):
        config.write_text(json.dumps({**default, "projects": projects}), encoding="utf-8")
        expect_equal(github_mcp_config(source, tmp_path), {"command": "local"})


def test_stdio_mcp_values_stay_in_the_child(tmp_path: Path) -> None:
    source = {
        "HOME": "test-home",
        "USERPROFILE": "test-profile",
        "CLAUDE_CONFIG_DIR": "test-config",
        "APPDATA": "test-appdata",
        "XDG_CONFIG_HOME": "test-xdg",
    }
    child = claude_env(tmp_path, source, authenticate=False)
    server = {
        "command": "${HOME}/test-cli",
        "args": ["${USERPROFILE}", "${CLAUDE_CONFIG_DIR}", "${OTHER:-test-default}"],
        "env": {"KEY": "${APPDATA}/${XDG_CONFIG_HOME}"},
    }
    expect_equal(github_mcp_file({}, source, child), None)
    path = github_mcp_file(server, source, child)
    require(path is not None)
    text = (tmp_path / ".claude" / "github.json").read_text(encoding="utf-8")
    expect("test-" not in text, "literal server values in the config")
    entry = json.loads(text)["mcpServers"]["github"]
    expect_equal(child[entry["command"][2:-1]], "test-home/test-cli")
    expect_equal(
        [child[arg[2:-1]] for arg in entry["args"]], ["test-profile", "test-config", "test-default"]
    )
    key = entry["env"]["KEY"]
    expect_equal(child[key[2:-1]], "test-appdata/test-xdg")
    for name in source:
        expect(Path(child[name]).is_relative_to(tmp_path.resolve()), "parent profile restored")
    with pytest.raises(ValueError, match="Unsupported GitHub MCP transport"):
        github_mcp_file({"type": "unknown"}, source, child)


@pytest.mark.parametrize(
    "server",
    [
        {"type": "http", "headers": None},
        {"command": ["test-value"]},
        {"args": "test-value"},
        {"env": {"KEY": ["test-value"]}},
        {"headers": {"Authorization": None}},
    ],
)
def test_malformed_server_fails_before_export(tmp_path: Path, server: Profile) -> None:
    child = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    with pytest.raises(ValueError, match=r"^Invalid GitHub MCP server fields$"):
        github_mcp_file(server, {}, child)
    expect_equal(child, {"CLAUDE_CONFIG_DIR": str(tmp_path)})
    expect(not (tmp_path / "github.json").exists(), "wrote an invalid server")
