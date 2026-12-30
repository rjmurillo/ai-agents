"""Fixtures for the factory loop tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory import loop_github
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from tests.factory.dispatcher_state_helpers import record_example

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def blueprint_dir(tmp_path: Path) -> Path:
    """Copy the real blueprint and prompts so a test can break them.

    Args:
        tmp_path: The test directory.

    Returns:
        The directory that holds the copy.
    """
    source = DEFAULT_BLUEPRINT.parent
    target = tmp_path / "loop"
    (target / "prompts").mkdir(parents=True)
    (target / "blueprint.yaml").write_text(
        (source / "blueprint.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    for prompt in (source / "prompts").glob("*.md"):
        (target / "prompts" / prompt.name).write_text("prompt\n", encoding="utf-8")
    return target


@pytest.fixture(autouse=True)
def authenticated_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pass the ``gh`` auth preflight, so a test never runs the real ``gh``."""
    monkeypatch.setattr(loop_github, "assert_gh_authenticated", lambda **_kwargs: None)


@pytest.fixture
def state_file(tmp_path: Path) -> Path:
    """Write the record shape of ``state-record.md`` as a state file.

    Returns:
        The path of the state file.
    """
    path = tmp_path / "state.json"
    path.write_text(json.dumps(record_example(), indent=2), encoding="utf-8")
    return path
