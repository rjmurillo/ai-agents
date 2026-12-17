"""Exercise the live probe launcher with disposable parent profiles and a fake CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.e2e import test_plugin_load_smoke as smoke
from tests.e2e.claude_probe import claude_env, github_mcp_config

# A real child checks the environment after platform-specific subprocess handling.
_FAKE_CLAUDE = """
import json, os, sys, time
from pathlib import Path

home = Path(os.environ["HOME"])
profile = Path(os.environ["USERPROFILE"])
config = Path(os.environ["CLAUDE_CONFIG_DIR"])
for root in (home / ".claude", profile / ".claude", config):
    sentinel = root / "projects" / "synthetic" / "old.jsonl"
    if sentinel.exists() and time.time() - sentinel.stat().st_mtime > 30 * 86400:
        sentinel.write_text("swept")
assert home == profile == config.parent
assert not (config / ".credentials.json").exists()
assert os.environ["CLAUDE_CODE_OAUTH_TOKEN"] == "test-access"
assert "test-refresh" not in os.environ.values()
assert "test-header" not in str(sys.argv)
assert "test-header" not in os.environ.values()
assert not (config / ".claude.json").exists()
source = Path(sys.argv[sys.argv.index("--mcp-config") + 1])
assert json.loads(source.read_text())["mcpServers"]["github"]["headers"]["X-Test"] == "test-header"
Path(sys.argv[1]).write_text(str(config), encoding="utf-8")
print(sys.argv[2])
"""


@pytest.mark.parametrize("custom_config", [False, True])
def test_github_probe_isolates_cleanup_and_keeps_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, custom_config: bool
) -> None:
    home, profile, custom = (tmp_path / name for name in ("home", "profile", "custom"))
    sentinels = []
    for root in (home / ".claude", profile / ".claude", custom):
        sentinel = root / "projects" / "synthetic" / "old.jsonl"
        sentinel.parent.mkdir(parents=True)
        sentinel.write_text("keep", encoding="utf-8")
        old = time.time() - 41 * 86400
        os.utime(sentinel, (old, old))
        sentinels.append(sentinel)

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    if custom_config:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(custom))
    for key in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
    ):
        monkeypatch.delenv(key, raising=False)
    parent = profile if os.name == "nt" else home
    config = custom if custom_config else parent / ".claude"
    source = (custom if custom_config else parent) / ".claude.json"
    github = {
        "type": "http",
        "url": "https://example.invalid",
        "headers": {"X-Test": "test-header"},
    }
    source.write_text(json.dumps({"mcpServers": {"github": github}}), encoding="utf-8")
    oauth = {"accessToken": "test-access", "refreshToken": "test-refresh"}
    (config / ".credentials.json").write_text(
        json.dumps({"claudeAiOauth": oauth}), encoding="utf-8"
    )
    events = [
        smoke._init_event({"name": "github", "status": "connected"}),
        *smoke._call_events(result_content="# ai-agents"),
    ]
    receipt = tmp_path / "receipt"
    real_run = subprocess.run

    def launch(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs["cwd"] == smoke.REPO_ROOT
        assert args == smoke._github_mcp_probe_command("claude", source.resolve())
        assert json.loads(args[args.index("--settings") + 1]) == {"disableAllHooks": True}
        script = [
            sys.executable,
            "-c",
            _FAKE_CLAUDE,
            str(receipt),
            "\n".join(map(json.dumps, events)),
        ]
        return real_run([*script, *args[1:]], **kwargs)

    monkeypatch.setattr(smoke, "resolve_executable", lambda _: "claude")
    monkeypatch.setattr(subprocess, "run", launch)
    smoke.test_claude_analyst_makes_a_live_github_mcp_read()
    assert all(path.read_text(encoding="utf-8") == "keep" for path in sentinels)
    assert not Path(receipt.read_text(encoding="utf-8")).exists()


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
    assert "old" not in env.values()
    assert env["ANTHROPIC_API_KEY"] == "explicit"
    assert env["SYSTEMROOT"] == "system" and env["PATH"] == "path"
    for key in ("APPDATA", "LOCALAPPDATA", "XDG_STATE_HOME", "CLAUDE_CONFIG_DIR"):
        assert Path(env[key]).is_relative_to(tmp_path.resolve())
    assert source["Home"] == "old"


def test_no_disk_login_for_custom_endpoint_or_version(tmp_path: Path) -> None:
    source = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    assert github_mcp_config(source) is None
    (tmp_path / ".claude.json").write_text('{"mcpServers":{"other":{}}}', encoding="utf-8")
    assert github_mcp_config(source) is None
    (tmp_path / ".credentials.json").write_text(
        '{"claudeAiOauth":{"accessToken":"test-access"}}', encoding="utf-8"
    )
    home = tmp_path / "home"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(home, source, authenticate=False)
    source["ANTHROPIC_BASE_URL"] = "https://example.invalid"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in claude_env(home, source)


def test_startup_and_grant_checks_use_disposable_profiles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(shutil, "which", lambda _: "claude.cmd")
    monkeypatch.setattr(smoke, "resolve_executable", lambda _: "claude.cmd")
    profiles: list[Path] = []

    def capture(
        args: list[str], *, env: dict[str, str], **_: object
    ) -> subprocess.CompletedProcess[str]:
        config = Path(env["CLAUDE_CONFIG_DIR"])
        assert config.is_dir() and config != tmp_path
        assert config.parent == Path(env["HOME"]) == Path(env["USERPROFILE"])
        profiles.append(config)
        if "--version" not in args:
            assert args[args.index("--agent") + 1] == "analyst"
            assert "--strict-mcp-config" in args
            assert json.loads(args[args.index("--mcp-config") + 1]) == {"mcpServers": {}}
        event = {"type": "system", "subtype": "init", "tools": ["Read"]}
        return subprocess.CompletedProcess(args, 0, json.dumps(event), "")

    monkeypatch.setattr(smoke, "_run_cli", capture)
    assert smoke._probe_cli_startup("claude") is None
    assert smoke._claude_init_tools("analyst") == {"Read"}
    assert len(set(profiles)) == 2
    assert not any(path.exists() for path in profiles)
