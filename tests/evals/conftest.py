"""Fixtures shared by the evals tests."""

from __future__ import annotations

import tempfile
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the judge at a fake provider with a fake token."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")


@pytest.fixture
def launch_folders_in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give pytest the relay and forge folders of a launch that the test never executes.

    `wv_run_exec.execute` deletes both folders. A test that replaces it, or only reads the
    launch, leaves them in the system temp folder.
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
