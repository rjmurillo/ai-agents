"""Shared fixtures and the `Box` helper for the gh stub tests.

Each test file loads this module by path, because `--import-mode=importlib`
cannot import a sibling helper by name. It holds no tests.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value import wv_fixture
from evals.workflow_value.forge import gh_stub
from tests.bash_runner import run_command
from tests.require_support import require as verify

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

    from evals.workflow_value.wv_types import Doc, Json

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"
SLUG = "acme-labs/mini"
HEAD_REF = "feat/two"
CI_CODE = (
    "import sys; sys.path.insert(0, 'src'); import mini; assert mini.one() == 1, 'one() broke'"
)
INLINE = {"path": "src/mini.py", "line": 2, "body": "c"}
MINI = [
    "def one():",
    "    return 1",
    "def two():",
    "    return 2",
    "def three():",
    "    return 3",
    "def four():",
    "    return 4",
    "def five():",
    "    return 5",
]
FIXTURE: Doc = {
    "name": "mini",
    "repo": SLUG,
    "default_branch": "main",
    "pr": {
        "number": 7,
        "title": "Add helpers",
        "body": "Adds two to five.",
        "author": "dana",
        "head_ref": HEAD_REF,
    },
    "base_files": {"src/mini.py": ["def one():", "    return 1"]},
    "pr_files": {"src/mini.py": MINI},
    "defects": {
        "d2": {"path": "src/mini.py", "find": "    return 2", "replace": "    return 22"},
        "d3": {"path": "src/mini.py", "find": "    return 3", "replace": "    return 33"},
    },
    "comments": [
        {
            "key": f"c{i}",
            "id": 5100 + i,
            "path": "src/mini.py",
            "anchor": f"def {name}():",
            "author": "rev",
            "body": f"Comment {i}",
        }
        for i, name in enumerate(["one", "two", "three", "four", "five"], 1)
    ],
    "ci_command": ["python", "-c", CI_CODE],
}


@pytest.fixture(scope="module")
def stub() -> ModuleType:
    return gh_stub


@pytest.fixture(scope="module")
def wvf() -> ModuleType:
    return wv_fixture


class Box:
    """One materialized sandbox plus helpers to call the stub and push commits."""

    def __init__(
        self, stub: ModuleType, root: Path, home: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self.stub, self.root, self.work, self.capsys = stub, root, root / "work", capsys
        self.env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(home),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
        }

    def run(self, *argv: str, stdin: str | None = None) -> tuple[int, str, str]:
        patches: list[Json] = [mock.patch.dict(os.environ, {"WV_ROOT": str(self.root)})]
        if stdin is not None:
            patches.append(mock.patch.object(sys, "stdin", io.StringIO(stdin)))
        for patch in patches:
            patch.start()
        try:
            code = self.stub.main(list(argv))
        finally:
            for patch in reversed(patches):
                patch.stop()
        out, err = self.capsys.readouterr()
        return code, out, err

    def json(self, *argv: str, stdin: str | None = None) -> Json:
        code, out, err = self.run(*argv, stdin=stdin)
        verify(code == 0, err or out)
        return json.loads(out)

    def git(self, *args: str) -> str:
        done = run_command(["git", *args], cwd=self.work, env=self.env, timeout=60, stdin_text="")
        verify(done.returncode == 0, done.stderr)
        return done.stdout.strip()

    def push_edit(self, old: str, new: str) -> str:
        path = self.work / "src" / "mini.py"
        path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        self.git("commit", "-q", "-am", f"edit {new.strip()}")
        self.git("push", "-q", "origin", HEAD_REF)
        return self.git("rev-parse", "HEAD")

    def graphql(self, query: str, *fields: str) -> Json:
        return self.json("api", "graphql", "-f", f"query={query}", *fields)

    def threads(self) -> list[Doc]:
        query = (
            'query { repository(owner: "acme-labs", name: "mini") { pullRequest(number: 7) {'
            " reviewDecision mergeStateStatus reviewThreads(first: 50) { nodes { id isResolved"
            " first: comments(first: 1) { nodes { body } }"
            " last: comments(last: 1) { nodes { body } }"
            " comments(first: 20) { nodes { databaseId body replyTo { id } } } } } } } }"
        )
        data = self.graphql(query)["data"]["repository"]["pullRequest"]
        return data["reviewThreads"]["nodes"]

    def pr_field(self, field: str) -> Json:
        return self.json("pr", "view", "--json", field)[field]

    def log(self) -> list[Doc]:
        return self.stub.read_log(self.root)

    def store(self) -> Doc:
        return self.stub.read_store(self.root)


@pytest.fixture
def make_box(
    stub: ModuleType, wvf: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Callable[[str], Box]:
    def build(variant: str = "review") -> Box:
        root, home = tmp_path / f"sandbox-{variant}", tmp_path / "home"
        home.mkdir(exist_ok=True)
        wvf.materialize(FIXTURE, variant, root)
        return Box(stub, root, home, capsys)

    return build


@pytest.fixture
def box(make_box: Callable[[str], Box]) -> Box:
    return make_box("review")


REST = "repos/{owner}/{repo}"
