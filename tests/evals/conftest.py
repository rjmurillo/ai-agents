"""Fixtures shared by the evals tests."""

from __future__ import annotations

import pytest


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the judge at a fake provider with a fake token."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")
