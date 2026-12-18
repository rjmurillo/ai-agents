"""Git repository builders for the check-paths tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from scripts.factory.loop_core import DEFAULT_BLUEPRINT, blueprint_repo_path
from tests.factory.factory_helpers import git

if TYPE_CHECKING:
    from pathlib import Path

BLUEPRINT_REL = blueprint_repo_path(DEFAULT_BLUEPRINT)
BLUEPRINT_TEXT = (
    "config:\n  protected_paths:\n    - evals/**\n    - scripts/factory/**\n"
    "    - .project-toolkit/factory/**\n    - .github/workflows/**\n"
)
FACTORY_PATTERN = ".project-toolkit/factory/**"
BLUEPRINT_PATTERNS = ["evals/**", "scripts/factory/**", FACTORY_PATTERN, ".github/workflows/**"]


def init_repo(path: Path, blueprint: str | None = BLUEPRINT_TEXT) -> None:
    git(path, "init", "-q", "-b", "main")
    (path / "keep.txt").write_text("a", encoding="utf-8")
    (path / "evals").mkdir()
    (path / "evals" / "old.yaml").write_text("a", encoding="utf-8")
    if blueprint is not None:
        write_blueprint(path, blueprint)
    commit(path, "base")


def write_blueprint(repo: Path, text: str) -> None:
    target = repo / BLUEPRINT_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def feature(repo: Path) -> None:
    git(repo, "checkout", "-q", "-b", "feature")


def write(repo: Path, name: str, text: str = "x") -> None:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
