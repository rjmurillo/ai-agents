"""Shared helpers of the freeze tests: a small repository tree and its protocol file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_freeze

if TYPE_CHECKING:
    from collections.abc import Mapping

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


CHANGED = "changed after the freeze"
# A file of the manifest that changed after the run of record (freeze commit 761938d122,
# 2026-12-15), with the hash of that change. The manifest keeps the hash of the run, so
# `wv_freeze.py check` names the file and a run does not start before a new freeze. The
# test at every commit leaves out the line of the file only while the file has this hash.
# A new freeze registers the file again, and its entry here is then removed.
REVIEWED_AFTER_FREEZE = {
    # The start checks refuse a rep count below 1 and a slot that the plan holds two times.
    f"{PACKAGE.as_posix()}/wv_run_start.py": (
        "2a5a397f11812fe1b9f4f82265884afab8c031ce4025c4860340ae12af9037ea"
    ),
}


def _has_hash(path: Path, held: str | None) -> bool:
    return held is not None and path.is_file() and wv_freeze.sha256_file(path) == held


def harness_problems(
    lines: list[str], repo: Path, reviewed: Mapping[str, str] = REVIEWED_AFTER_FREEZE
) -> list[str]:
    """Keep the problem lines that the test at every commit counts.

    Two kinds of line are left out. The first says that the lean builder script changed or
    is missing: other work changes that script. The second says that a file of `reviewed`
    changed, and the file under `repo` has the hash that `reviewed` holds for it. For both,
    `wv_freeze.py check` and a run start still refuse the tree. Every other line stays.

    Returns:
        The lines that the test at every commit counts, in their order.
    """
    kept = []
    for line in lines:
        name, _, state = line.partition(": ")
        builder = name == wv_freeze.LEAN_BUILDER and state in {CHANGED, "missing"}
        pinned = state == CHANGED and _has_hash(repo / name, reviewed.get(name))
        if not (builder or pinned):
            kept.append(line)
    return kept


def _protocol(repo: Path) -> Path:
    return repo / PACKAGE / "protocol.json"


def _cfg(repo: Path) -> dict[str, str]:
    return dict(json.loads(_protocol(repo).read_text(encoding="utf-8")))
