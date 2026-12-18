"""Fixtures for the friction skill tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _approved_temp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``tmp_path`` an approved body-file root, whatever ``--basetemp`` the run uses.

    ``github_core.validation`` reads ``TMPDIR`` when it checks a body file path. A CI run
    with ``--basetemp`` outside the system temp directories would otherwise put every
    fixture body file outside the approved roots. A path outside ``tmp_path`` stays refused.
    """
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    # A host that exports the plugin root must not redirect the lib directory the filer loads.
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    monkeypatch.delenv("COPILOT_PLUGIN_ROOT", raising=False)
