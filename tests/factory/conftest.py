"""Fixtures for the factory loop tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.factory.loop_core import DEFAULT_BLUEPRINT


@pytest.fixture
def blueprint_dir(tmp_path: Path) -> Path:
    """A copy of the real blueprint and prompts that a test can break."""
    source = DEFAULT_BLUEPRINT.parent
    target = tmp_path / "loop"
    (target / "prompts").mkdir(parents=True)
    (target / "blueprint.yaml").write_text(
        (source / "blueprint.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    for prompt in (source / "prompts").glob("*.md"):
        (target / "prompts" / prompt.name).write_text("prompt\n", encoding="utf-8")
    return target
