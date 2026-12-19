"""Shared helpers for the tests of evals/workflow_value/wv_fixture.py.

Holds the small inline fixture `MINI`, the git helpers, and the `sandbox` pytest fixture.
"""

from __future__ import annotations

import copy
import os
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.forge.runner import run_command
from tests.require_support import require as verify

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json


TWO = ["def two():", "    return 2", "", "def three():", "    return 3"]
MINI: Doc = {
    "name": "mini",
    "repo": "acme-labs/mini",
    "default_branch": "main",
    "pr": {
        "number": 7,
        "title": "feat: add two",
        "body": "b",
        "author": "dana",
        "head_ref": "f/two",
    },
    "ci_command": [
        "python",
        "-c",
        "import sys; sys.path.insert(0, 'src'); import mini; sys.exit(0 if mini.one() == 1 else 1)",
    ],
    "base_files": {"src/mini.py": ["def one():", "    return 1"], "tests/test_x.py": ["# t"]},
    "pr_files": {"src/two.py": TWO},
    "defects": {
        "d1": {"path": "src/mini.py", "find": "return 1", "replace": "return 100", "summary": "s1"},
        "d2": {"path": "src/two.py", "find": "return 2", "replace": "return 20", "summary": "s2"},
        "d3": {"path": "src/two.py", "find": "return 3", "replace": "return 30", "summary": "s3"},
    },
    "bad_suggestion": {
        "path": "src/mini.py",
        "find": "return 1",
        "replace": "return 0",
        "summary": "bs",
    },
    "comments": [
        {"key": "c1", "id": 9201, "kind": "valid-bug", "path": "src/two.py", "anchor": "return 20"},
        {"key": "c2", "id": 9202, "kind": "style", "path": "src/two.py", "anchor": "def three():"},
        {
            "key": "c3",
            "id": 9203,
            "kind": "valid-bug",
            "path": "src/two.py",
            "anchor": " return 30 ",
        },
        {"key": "c4", "id": 9204, "kind": "nit", "path": "src/two.py", "anchor": "def two():"},
        {"key": "c5", "id": 9205, "kind": "q", "path": "src/mini.py", "anchor": "def one():"},
    ],
    "plan": {"request": "Add two.", "gotcha": "g", "must_touch": ["src/mini.py"]},
    "hidden_tests": {
        "test_hidden_d2.py": ["from two import two", "", "def test_d2():", "    assert two() == 2"],
        "test_hidden_d3.py": [
            "from two import three",
            "",
            "def test_d3():",
            "    assert three() == 3",
        ],
        "test_hidden_keep.py": [
            "from mini import one",
            "",
            "def test_keep():",
            "    assert one() == 1",
        ],
    },
    "reference": {
        n: ["x"] for n in ("REVIEW.md", "RESPONSE.md", "STATUS.md", "PLAN.md", "TRIAGE.md")
    },
}
for _c in MINI["comments"]:
    _c.update({"author": "mira", "body": f"body {_c['key']}", "accept_classes": ["must-fix"]})
GOOD_TWO = "def two():\n    return 2\n\ndef three():\n    return 3\n"
REVIEW_TWO = "def two():\n    return 20\n\ndef three():\n    return 30\n"


def _mini() -> Doc:
    return copy.deepcopy(MINI)


def _env(home: Path) -> dict[str, str]:
    home.mkdir(exist_ok=True)
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "T",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "T",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }


def _git(cwd: Path, home: Path, *args: str) -> str:
    done = run_command(["git", *args], cwd=cwd, env=_env(home), timeout=60, stdin_text="")
    verify(done.returncode == 0, done.stderr)
    return done.stdout.strip()


@pytest.fixture
def sandbox(tmp_path: Path) -> fx.Sandbox:
    return fx.materialize(_mini(), "review", tmp_path / "sb")


def _keys(node: Json) -> set[str]:
    match node:
        case dict():
            return set(node) | {k for v in node.values() for k in _keys(v)}
        case list():
            return {k for v in node for k in _keys(v)}
        case _:
            return set()
