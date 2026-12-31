"""Shared parts of the dispatcher state tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts.ci.merge_tree_materialization import run_git
from scripts.factory import dispatcher_state as ds
from tests.lib.expectations import expect

ROOT = Path(__file__).resolve().parents[2]
DISPATCHER = ROOT / ".project-toolkit/factory/dispatcher"
NOW = "2026-12-29T12:00:00Z"


def record_example() -> dict:
    text = (DISPATCHER / "state-record.md").read_text(encoding="utf-8")
    block = re.search(r"```json\n(.*?)```", text, re.DOTALL)
    if block is None:
        pytest.fail("state-record.md holds no json block")
    return json.loads(block[1])


def pinned(version: str) -> dict:
    return {"cycle": "1", "commit": version, "version": version, "pinned_at": NOW}


class Repo:
    """A Git repository with one definition file and one other file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str) -> str:
        result = run_git(self.path, *args)
        expect(result.returncode == 0, result.stderr)
        return result.stdout.strip()

    def commit(self, name: str, text: str) -> str:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"{name}: {text}")
        return self.git("rev-parse", "HEAD")


def run(capsys: pytest.CaptureFixture[str], *argv: str | Path) -> tuple[int, dict, str]:
    code = ds.main([str(item) for item in argv])
    captured = capsys.readouterr()
    return code, json.loads(captured.out), captured.err
