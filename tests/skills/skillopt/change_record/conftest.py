"""A small repository, a valid record, and one call of the check."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPO_ROOT / "src/claude/skills/skillopt/scripts/change_record.py"
sys.path.insert(0, str(SCRIPT.parent))
try:
    import _change_sweep as change_sweep
    import change_record
finally:
    sys.path.remove(str(SCRIPT.parent))

__all__ = ["change_record", "change_sweep"]

Check = Callable[..., tuple[int, str, str]]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def symlink(path: Path, target: str | Path) -> None:
    """Create a link, or skip the test on a host that refuses links."""
    try:
        path.symlink_to(target)
    except OSError as exc:
        pytest.skip(f"this host cannot create a link: {exc}")


def commit(repo: Path) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    git(repo, "add", "-A")
    git(repo, *who, "commit", "-q", "-m", "test")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / "rule.md").write_text("Local workers go first.\n", encoding="utf-8")
    commit(root)
    return root


def make_record(**changes: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema": "instruction-change/1",
        "type": "ruling-reversal",
        "rule": "Local workers go first.",
        "evidence": [
            {"kind": "ruling", "ref": "issue 12", "date": "2026-12-12", "result": "reversed"}
        ],
        "carriers": [{"path": "rule.md", "must_contain": "Local workers go first"}],
        "retired": ["hosted workers go first"],
        "history": [],
        "exclude": [],
        "live_carriers": [],
        "verification": {"command": "pytest", "before": "3 failed", "after": "3 passed"},
    }
    record.update(changes)
    return record


@pytest.fixture
def check(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Check:
    def run(record: Any, where: Path | None = None) -> tuple[int, str, str]:
        path = tmp_path / "change.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        code = change_record.main(["check", "--repo", str(where or repo), "--record", str(path)])
        out, err = capsys.readouterr()
        return code, out, err

    return run
