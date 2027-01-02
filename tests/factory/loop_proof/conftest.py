"""A store over a real throwaway git repository."""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import judge_scene, process
from scripts.factory.loop_proof.fake_github import gh_client
from scripts.factory.loop_proof.fake_github import server as fake_server
from scripts.factory.loop_proof.fake_github.cli import Call, Gh
from scripts.factory.loop_proof.fake_github.server import SOCKET_NAME, Server
from scripts.factory.loop_proof.fake_github.store import Item, Store
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_github import JudgeGh

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

SKILL = Path(__file__).parents[3] / ".claude/skills/github/scripts/pr"
IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")


class Repository:
    """A work tree, its bare origin, and the fake GitHub on top of it."""

    def __init__(self, tmp_path: Path) -> None:
        self.tree = tmp_path / "tree"
        self.tree.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit({"page.md": "one\n"}, "chore: import")
        origin = str(tmp_path / "origin.git")
        process.check(["git", "clone", "-q", "--bare", str(self.tree), origin])
        self.origin = Path(origin)
        self.gh = Gh(Store(tmp_path / "github.json", self.origin))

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

    @contextmanager
    def _served(self, folder: Path) -> Generator[dict[str, str]]:
        server = Server(folder, self.gh.store, folder / "calls.jsonl")
        Thread(target=server.serve_forever, daemon=True).start()
        # The path of a socket has a limit of 108 bytes, and a scratch folder can be longer.
        handle = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        short = f"/proc/{os.getpid()}/fd/{handle}/{SOCKET_NAME}"
        try:
            yield {**os.environ, "GH_SERVICE_SOCKET": short}
        finally:
            server.shutdown()
            server.server_close()
            os.close(handle)

    @contextmanager
    def serving(self, folder: Path) -> Generator[Callable[..., process.Done]]:
        """Serve the store on a socket, as a run does.

        Yields:
            A call of the client program.
        """
        program = [sys.executable, str(gh_client.__file__)]
        with self._served(folder) as env:
            yield lambda *args: process.run([*program, *args], process.Setup(self.tree, env))

    @contextmanager
    def skill(self, folder: Path) -> Generator[Callable[..., process.Done]]:
        """Serve the store to the real scripts of the GitHub skill.

        Yields:
            A call of one script on pull request 9001, or on the thread that its arguments name.
            Its ``gh`` is the client of the fake.
        """
        shim = folder / "bin/gh"
        shim.parent.mkdir()
        shim.write_text(
            f'#!/bin/sh\nexec {sys.executable} {gh_client.__file__} "$@"\n', encoding="utf-8"
        )
        shim.chmod(0o755)
        home = ["--owner", "rjmurillo", "--repo", "ai-agents"]
        with self._served(folder) as env:
            # An empty home holds no login, so no call can reach the real GitHub.
            env |= {"PATH": f"{shim.parent}:{env['PATH']}", "HOME": str(folder)}
            for name in ("GH_TOKEN", "GITHUB_TOKEN"):
                env.pop(name, None)
            setup = process.Setup(self.tree, env)
            on_pull = ["--pull-request", "9001"]
            yield lambda name, *args: process.run(
                [
                    *(sys.executable, str(SKILL / name), *home),
                    *([] if "--thread-id" in args else on_pull),
                    *args,
                ],
                setup,
            )


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    return Repository(tmp_path)


@pytest.fixture
def pull(repository: Repository, monkeypatch: pytest.MonkeyPatch) -> Item:
    """Open a pull request on the fake of the judge cases, with 140 green checks.

    Returns:
        Its record. The checks of page two are its last ones.
    """
    monkeypatch.setattr(fake_server, "Gh", JudgeGh)
    repository.gh = JudgeGh(repository.gh.store)
    repository.branch("fix/page", {"page.md": "two\n"})
    repository.call("pr", "create", "--head", "fix/page", "--title", "t", "--body", "b")
    shown: Item = repository.gh.store.item(9001)["pr"]
    rows = judge_scene.check_rows(CASES["red-page-two"])
    green = [{**row, "conclusion": "SUCCESS"} for row in rows]
    shown.update(checks=green, threads=[], logs={})
    return shown
