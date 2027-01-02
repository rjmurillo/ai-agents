"""Shared setup for the CLI smoke tests."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation.lefthook_failure_report import (
    CLAUDE_AUTH_NOTICE_FILE_ENV,
    CLAUDE_AUTH_SKIP_PREFIX,
)

if TYPE_CHECKING:
    from collections.abc import Generator

# Allow the smoke scripts to import sibling modules under --import-mode=importlib.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import local_smoke_guard


@pytest.fixture(autouse=True)
def _isolate_mock_claude_login(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only live Claude tests may look up a stored login before process launch."""
    if request.node.get_closest_marker("claude") is None:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "mock-claude"))


@pytest.fixture(autouse=True)
def _local_claude_services(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Generator[None]:
    """Give Claude tests a local API and GitHub server when the caller asks for them."""
    wanted = os.environ.get("CLAUDE_E2E_LOCAL_API") == "1"
    if not wanted or request.node.get_closest_marker("claude") is None:
        yield
        return
    from tests.e2e import claude_api_stub

    for name in claude_api_stub.LOGIN_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    profile = tmp_path / "local-claude-profile"
    profile.mkdir()
    checkout = Path(__file__).resolve().parents[2]
    registration = json.dumps(claude_api_stub.github_registration(checkout))
    (profile / ".claude.json").write_text(registration, encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(profile))
    with claude_api_stub.local_claude_api() as variables:
        for name, value in variables.items():
            monkeypatch.setenv(name, value)
        yield


def pytest_configure(config: pytest.Config) -> None:
    """Refuse any Copilot launch when the pre-push gate runs the local smoke.

    This runs when pytest loads this conftest, before it imports or collects
    the test modules here, so a launch at import time is refused too.
    """
    if local_smoke_guard.guard_active():
        local_smoke_guard.install(lambda target, name, value: setattr(target, name, value))
        local_smoke_guard.install_path_shim()


def pytest_unconfigure(config: pytest.Config) -> None:
    """Put the real ``subprocess.Popen``, ``os`` spawns, and ``PATH`` back at session end."""
    local_smoke_guard.uninstall()


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Let the local hook report a skipped probe without exposing its output."""
    marker = os.environ.get(CLAUDE_AUTH_NOTICE_FILE_ENV)
    if not marker or not report.skipped or not isinstance(report.longrepr, tuple):
        return
    if report.longrepr[2].startswith(f"Skipped: {CLAUDE_AUTH_SKIP_PREFIX}"):
        try:
            Path(marker).touch()
        except OSError as error:
            print(f"Claude smoke: cannot report the authentication skip: {error}", file=sys.stderr)
