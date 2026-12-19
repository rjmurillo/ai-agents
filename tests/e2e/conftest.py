"""Shared setup for the CLI smoke tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from scripts.validation.lefthook_failure_report import CLAUDE_AUTH_NOTICE_FILE_ENV

# Allow the smoke scripts to import sibling modules under --import-mode=importlib.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import local_smoke_guard
from smoke_skip_policy import CLAUDE_AUTH_SKIP_PREFIX


@pytest.fixture(autouse=True)
def _isolate_mock_claude_login(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only live Claude tests may look up a stored login before process launch."""
    if request.node.get_closest_marker("claude") is None:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "mock-claude"))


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
