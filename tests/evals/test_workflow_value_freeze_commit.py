"""Tests for the problem lines that the freeze test counts at every commit.

Each test builds a small repository tree under `tmp_path`.
`test_the_committed_tree_equals_the_manifest_of_a_frozen_protocol` counts the lines that
`harness_problems` keeps. Two kinds of line are excluded from the reported problems: a
changed or missing lean builder, and a changed file of the manifest that has the hash that
`REVIEWED_AFTER_FREEZE` holds for it. The run itself still checks both.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_freeze
from tests.evals.workflow_value_freeze_support import (
    PACKAGE,
    REVIEWED_AFTER_FREEZE,
    _protocol,
    _repo,
    harness_problems,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

SCORE = f"{PACKAGE.as_posix()}/wv_score.py"


def _frozen(tmp_path: Path) -> Path:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    return repo


def _cfg(repo: Path) -> Doc:
    doc: Doc = json.loads(_protocol(repo).read_text(encoding="utf-8"))
    return doc


def _counted(repo: Path) -> list[str]:
    return harness_problems(wv_freeze.problems(_cfg(repo), repo), repo)


def test_a_changed_lean_builder_is_a_problem_that_the_commit_test_does_not_count(
    tmp_path: Path,
) -> None:
    repo = _frozen(tmp_path)
    (repo / wv_freeze.LEAN_BUILDER).write_text("L = 2\n", encoding="utf-8")
    verify_equal(
        wv_freeze.problems(_cfg(repo), repo),
        [f"{wv_freeze.LEAN_BUILDER}: changed after the freeze"],
    )
    verify_equal(_counted(repo), [])


def test_a_missing_lean_builder_is_a_problem_that_the_commit_test_does_not_count(
    tmp_path: Path,
) -> None:
    repo = _frozen(tmp_path)
    (repo / wv_freeze.LEAN_BUILDER).unlink()
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [f"{wv_freeze.LEAN_BUILDER}: missing"])
    verify_equal(_counted(repo), [])


def test_a_changed_or_missing_command_runner_gives_no_problem_line(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    (repo / wv_freeze.RUNNER).write_text("B = 2\n", encoding="utf-8")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])
    (repo / wv_freeze.RUNNER).unlink()
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_a_changed_harness_file_is_counted_beside_a_changed_lean_builder(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    (repo / wv_freeze.LEAN_BUILDER).write_text("L = 2\n", encoding="utf-8")
    (repo / SCORE).write_text("X = 2\n", encoding="utf-8")
    verify_equal(_counted(repo), [f"{SCORE}: changed after the freeze"])


def test_a_missing_and_an_unregistered_harness_file_are_counted(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    (repo / SCORE).unlink()
    (repo / PACKAGE / "wv_new.py").write_text("N = 1\n", encoding="utf-8")
    verify_equal(
        _counted(repo),
        [
            f"{SCORE}: registered and missing",
            f"{PACKAGE.as_posix()}/wv_new.py: not registered",
        ],
    )


def test_a_changed_protocol_field_and_a_wrong_digest_are_counted(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    cfg = _cfg(repo)
    cfg["reps"] = 11
    cfg["frozen"]["digest"] = "0" * 64
    verify_equal(
        harness_problems(wv_freeze.problems(cfg, repo), repo),
        [
            "protocol.json: a field changed after the freeze",
            "protocol.json: frozen.digest does not match the stored file hashes",
        ],
    )


def test_a_frozen_block_without_the_builder_hash_or_the_manifest_is_counted(
    tmp_path: Path,
) -> None:
    repo = _frozen(tmp_path)
    cfg = _cfg(repo)
    cfg["frozen"].pop("lean_builder_sha256")
    verify_equal(
        harness_problems(wv_freeze.problems(cfg, repo), repo),
        [f"{wv_freeze.LEAN_BUILDER}: the frozen block holds no lean_builder_sha256"],
    )
    cfg["frozen"].pop("files")
    verify_equal(
        harness_problems(wv_freeze.problems(cfg, repo), repo),
        ["the protocol is frozen and holds no manifest"],
    )


def test_no_other_file_outside_the_harness_is_exempt_from_the_commit_check(
    tmp_path: Path,
) -> None:
    other = ["scripts/other.py: missing", "scripts/other.py: changed after the freeze"]
    lines = [f"{wv_freeze.LEAN_BUILDER}: missing", *other]
    verify_equal(harness_problems(lines, _repo(tmp_path)), other)


def test_a_changed_harness_file_with_its_reviewed_hash_is_not_counted(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    (repo / SCORE).write_text("X = 2\n", encoding="utf-8")
    lines = wv_freeze.problems(_cfg(repo), repo)
    verify_equal(lines, [f"{SCORE}: changed after the freeze"])
    reviewed = {SCORE: wv_freeze.sha256_file(repo / SCORE)}
    verify_equal(harness_problems(lines, repo, reviewed), [])
    verify_equal(harness_problems(lines, repo, {}), lines)


def test_a_reviewed_harness_file_that_changed_again_is_counted(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    (repo / SCORE).write_text("X = 2\n", encoding="utf-8")
    reviewed = {SCORE: wv_freeze.sha256_file(repo / SCORE)}
    (repo / SCORE).write_text("X = 3\n", encoding="utf-8")
    lines = wv_freeze.problems(_cfg(repo), repo)
    verify_equal(harness_problems(lines, repo, reviewed), [f"{SCORE}: changed after the freeze"])


def test_a_reviewed_harness_file_that_is_missing_is_counted(tmp_path: Path) -> None:
    repo = _frozen(tmp_path)
    reviewed = {SCORE: wv_freeze.sha256_file(repo / SCORE)}
    (repo / SCORE).unlink()
    lines = wv_freeze.problems(_cfg(repo), repo)
    verify_equal(harness_problems(lines, repo, reviewed), [f"{SCORE}: registered and missing"])


def test_each_reviewed_file_is_a_changed_file_of_the_committed_manifest() -> None:
    repo = wv_freeze.REPO
    held = _cfg(repo)["frozen"]["files"]
    for name, sha in REVIEWED_AFTER_FREEZE.items():
        verify(name in held, f"{name} is not a file of the manifest")
        verify(held[name] != sha, f"{name} has the hash of the freeze: remove its entry")
        verify_equal(wv_freeze.sha256_file(repo / name), sha)
