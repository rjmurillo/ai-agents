"""Shared fixtures and helpers for the lean plugin build tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, TypeVar

import pytest
import yaml

from scripts import build_lean_plugin as lean

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.lean_frontmatter import JsonValue

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
DIGEST_HEX_LENGTH = 64
HINTS_IN_FIXTURE = 2
KEY = "disable-model-invocation"
KEY_ON = True
SKILL_BODY = "---\nname: build\n---\n"
_T = TypeVar("_T")


def expect(message: str, *, ok: bool) -> None:
    if not ok:
        pytest.fail(message)


def expect_equal(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def make_plugin(root: Path, skills: dict[str, str]) -> Path:
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "project-toolkit"}), encoding="utf-8"
    )
    (root / "agents").mkdir()
    (root / "agents" / "analyst.md").write_text("---\nname: analyst\n---\nbody\n", encoding="utf-8")
    for name, text in skills.items():
        (root / "skills" / name).mkdir(parents=True)
        (root / "skills" / name / "SKILL.md").write_bytes(text.encode("utf-8"))
    return root


def frontmatter_of(text: str) -> dict[str, JsonValue]:
    return yaml.safe_load(text.replace("\r\n", "\n").split("---\n")[1])


def run_build(src: Path, out: Path, *extra: str) -> int:
    return lean.main(["--source", str(src), "--out", str(out), *extra])


def read_marketplace(out: Path) -> dict[str, JsonValue]:
    path = out / ".claude-plugin" / "marketplace.json"
    return json.loads(path.read_text(encoding="utf-8"))
