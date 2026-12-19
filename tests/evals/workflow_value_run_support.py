"""Shared helpers of the run tests: the model names, a mini fixture, and the fixtures.

`clean_env` gives each test a fresh home and a git identity. `provider` sets the
provider variables. `_assets` builds the arm assets of one temp folder.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value.forge.runner import run_command
from tests.require_support import require as verify

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
MODEL, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
MINI: Doc = {
    "name": "mini", "repo": "acme-labs/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat: two", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["python", "-c", "import sys; sys.path.insert(0, 'src'); import mini"],
    "base_files": {"src/mini.py": ["def one():", "    return 1"], "tests/test_x.py": ["# t"]},
    "pr_files": {"src/two.py": ["def two():", "    return 2"]}, "hidden_tests": {},
    "defects": {"d2": {"path": "src/two.py", "find": "return 2", "replace": "return 3"},
                "d3": {"path": "src/two.py", "find": "def two", "replace": "def tw0"}},
}  # fmt: skip
MIN_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS = 1.9, 10
TRACK = {"variant": "review", "deliverable": "REVIEW.md"}


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "devhome").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "devhome"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "T")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@x.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "LANG", "LC_ALL", "TZ"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")


def _assets(tmp: Path, *, lean: bool = True) -> Json:
    lean_dir = tmp / "lean" / "project-toolkit" if lean else None
    return arms.Assets("c0", tmp / "export", lean_dir, "dg", sys.executable, tmp / "vbin")


def _git(cwd: Path, *args: str) -> str:
    done = run_command(["git", *args], cwd=cwd, env=dict(os.environ), timeout=60, stdin_text="")
    verify(done.returncode == 0, done.stderr)
    return done.stdout.strip()
