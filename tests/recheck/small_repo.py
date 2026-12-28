"""A small repository on disk, and the definitions that the recheck tests run on it."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from scripts.recheck import check, definitions

REPO = Path(__file__).resolve().parents[2]
COUNTER = """\
import pathlib, sys
state = pathlib.Path.home() / "seen"
print("again" if state.exists() else "first")
state.write_text("x")
"""
#: Works in one process only: nothing reaches the home folder.
FORGETFUL = "print('first')\n"
RESTART = {
    "id": "restart",
    "kind": "steps",
    "condition": "a restart",
    "touches": ["app/*.py"],
    "steps": [
        {"name": "start", "run": ["{python}", "app/job.py"], "expect": {"stdout_has": ["first"]}},
        {"name": "restart", "run": ["{python}", "app/job.py"], "expect": {"stdout_has": ["again"]}},
    ],
}
COLD = {
    "id": "cold",
    "kind": "each-file",
    "condition": "a cold start",
    "touches": ["app/*.py"],
    "steps": [{"name": "{file}", "run": ["{python}", "{file}"]}],
}
SCHEDULED = {
    "id": "nightly",
    "kind": "scheduled",
    "condition": "the scheduled run",
    "workflow": "nightly.yml",
    "touches": ["nightly/**"],
}


class Repo:
    """A repository on disk with one commit per call."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.path), *args], check=True, capture_output=True, encoding="utf-8"
        ).stdout.strip()

    def commit(self, files: dict[str, str]) -> str:
        for name, text in files.items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")


def suite(*rows: dict[str, Any]) -> dict[str, str]:
    return {definitions.DEFINITIONS: json.dumps({"definitions": list(rows)})}


def judged(repo: Repo, commit: str) -> dict[str, Any]:
    merge = check.Merge(7, commit, "2026-12-20T00:00:00Z", (3,))
    return check.check_merge(repo.path, merge, repo.git("rev-parse", "HEAD"))
