"""A store over a real throwaway git repository."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.fake_github.cli import Call, Gh
from scripts.factory.loop_proof.fake_github.store import Store

if TYPE_CHECKING:
    from pathlib import Path

IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")


class Repository:
    """A work tree, its bare origin, and the fake GitHub on top of it."""

    def __init__(self, folder: Path) -> None:
        self.tree = folder / "tree"
        self.origin = folder / "origin.git"
        self.tree.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit({"page.md": "one\n"}, "chore: import")
        process.check(["git", "clone", "-q", "--bare", str(self.tree), str(self.origin)])
        self.gh = Gh(Store(folder / "github.json", self.origin))

    def git(self, *args: str) -> str:
        return process.check(["git", "-C", str(self.tree), *IDENTITY, *args])

    def commit(self, files: dict[str, str], message: str) -> str:
        for name, text in files.items():
            path = self.tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)
        return self.git("rev-parse", "HEAD")

    def branch(self, name: str, files: dict[str, str]) -> str:
        self.git("checkout", "-q", "-b", name, "main")
        head = self.commit(files, f"fix: {name}")
        self.git("push", "-q", str(self.origin), name)
        return head

    def call(self, *args: str, files: dict[str, str] | None = None) -> tuple[int, str, str]:
        return self.gh.run(Call(list(args), files or {}, ""))


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    return Repository(tmp_path)
