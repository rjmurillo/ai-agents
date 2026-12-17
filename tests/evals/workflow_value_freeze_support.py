"""Shared helpers of the freeze tests: a small repository tree and its protocol file."""

from __future__ import annotations

import json
from pathlib import Path

from evals.workflow_value import wv_freeze

PACKAGE = Path("evals") / "workflow_value"


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    for rel, body in {
        "wv_score.py": "X = 1\n",
        "wv_report.py": "R = 1\n",
        "tasks.json": "{}\n",
        "splits.json": "{}\n",
        "forge/gh.py": "G = 1\n",
        "fixtures/one/fixture.json": "{}\n",
        "README.md": "text\n",
    }.items():
        path = repo / PACKAGE / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "bash_runner.py").write_text("B = 1\n", encoding="utf-8")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "build_lean_plugin.py").write_text("L = 1\n", encoding="utf-8")
    protocol = {"status": "draft", "arm_commit": "a" * 40, "reps": 10}
    (repo / PACKAGE / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    return repo


def harness_problems(lines: list[str]) -> list[str]:
    """Keep the problem lines that the test at every commit counts.

    A line that says the lean builder script changed or is missing is left out. Other work
    changes that script, and `wv_freeze.py check` and a run start still refuse it. Every
    other line stays.

    Returns:
        The lines that the test at every commit counts, in their order.
    """
    kept = []
    for line in lines:
        name, _, state = line.partition(": ")
        builder = name == wv_freeze.LEAN_BUILDER
        if not (builder and state in {"changed after the freeze", "missing"}):
            kept.append(line)
    return kept


def _protocol(repo: Path) -> Path:
    return repo / PACKAGE / "protocol.json"


def _cfg(repo: Path) -> dict[str, str]:
    return dict(json.loads(_protocol(repo).read_text(encoding="utf-8")))
