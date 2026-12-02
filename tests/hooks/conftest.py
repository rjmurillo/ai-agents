"""Shared pytest fixtures for hook tests."""

from __future__ import annotations

import io
import os
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture
def mock_stdin(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Create a factory fixture for mocking stdin with content.

    Returns a function that sets sys.stdin to a StringIO with the given content.
    Use io.StringIO for cleaner stdin mocking since it has real read() and isatty()
    methods.

    Example:
        def test_something(mock_stdin):
            mock_stdin('{"tool_input": {"command": "test"}}')
            assert main() == 0
    """

    def _mock_stdin(content: str) -> None:
        monkeypatch.setattr("sys.stdin", io.StringIO(content))

    return _mock_stdin


# DEBUG-7973 (revert before merge): surface failing node IDs as check
# annotations. The Harden Runner post step buries pytest output beyond the
# log tail APIs, so the summary hook re-emits the verdict where it stays
# readable. Gated on WINDOWS_TEST_FILES: only the Windows lane sets it.
def pytest_terminal_summary(terminalreporter, exitstatus, config):
    _ = config
    if os.environ.get("WINDOWS_TEST_FILES") is None:
        return
    failed = []
    for category in ("failed", "error"):
        if category in terminalreporter.stats:
            failed.extend(terminalreporter.stats[category])
    if failed:
        names = " | ".join(report.nodeid.replace("::", "#") for report in failed[:30])
        print(f"::error::windows-lane failures: {names[:2000]}")
        detail = str(failed[0].longreprtext)
        flat = " // ".join(line.strip() for line in detail.splitlines() if line.strip())
        flat = flat.replace("%", "%25").replace("::", "#")
        print(f"::error::windows-lane first failure: {flat[:1500]}")
    print(f"::warning::windows-lane exit={exitstatus}")
