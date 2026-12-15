"""Tests for the hash of the lean builder script that the freeze records.

Each test builds a small repository tree under `tmp_path`.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_freeze
from tests.evals.workflow_value_freeze_support import _protocol, _repo
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

BUILDER = "scripts/build_lean_plugin.py"


def _builder(repo: Path) -> Path:
    return repo / BUILDER


def _cfg(repo: Path) -> Doc:
    doc: Doc = json.loads(_protocol(repo).read_text(encoding="utf-8"))
    return doc


def test_write_stores_the_hash_of_the_lean_builder(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    cfg = wv_freeze.write(_protocol(repo), repo)
    verify_equal(cfg["frozen"]["lean_builder_sha256"], wv_freeze.sha256_file(_builder(repo)))
    verify_equal(_cfg(repo)["frozen"]["lean_builder_sha256"], cfg["frozen"]["lean_builder_sha256"])
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_a_changed_lean_builder_is_a_problem_and_a_restored_one_is_not(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    _builder(repo).write_text("L = 2\n", encoding="utf-8")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [f"{BUILDER}: changed after the freeze"])
    _builder(repo).write_text("L = 1\n", encoding="utf-8")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_a_frozen_block_without_the_lean_builder_key_gives_a_clear_problem(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    cfg = _cfg(repo)
    cfg["frozen"].pop("lean_builder_sha256")
    verify_equal(
        wv_freeze.problems(cfg, repo),
        [f"{BUILDER}: the frozen block holds no lean_builder_sha256"],
    )


def test_a_missing_lean_builder_is_a_problem_of_a_frozen_protocol(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    _builder(repo).rename(repo / "scripts" / "gone.py")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [f"{BUILDER}: missing"])


def test_a_draft_protocol_ignores_the_lean_builder(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _builder(repo).write_text("L = 3\n", encoding="utf-8")
    verify("frozen" not in _cfg(repo))
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_the_protocol_field_hash_does_not_cover_the_frozen_block(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    cfg = wv_freeze.write(_protocol(repo), repo)
    plain = {name: value for name, value in cfg.items() if name != "frozen"}
    verify_equal(wv_freeze.fields_digest(cfg), wv_freeze.fields_digest(plain))
    verify_equal(wv_freeze.fields_digest(cfg), cfg["frozen"]["protocol"])


def test_stamp_refuses_a_lean_builder_that_changed_after_the_freeze(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    out = tmp_path / "runs"
    _builder(repo).write_text("L = 2\n", encoding="utf-8")
    verify_equal(
        wv_freeze.stamp(out, _protocol(repo), repo), [f"{BUILDER}: changed after the freeze"]
    )
    verify(not out.exists())
    _builder(repo).write_text("L = 1\n", encoding="utf-8")
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])


def test_stamp_refuses_a_frozen_protocol_with_no_stored_lean_builder_hash(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    cfg = _cfg(repo)
    cfg["frozen"].pop("lean_builder_sha256")
    _protocol(repo).write_text(json.dumps(cfg), encoding="utf-8")
    out = tmp_path / "runs"
    verify_equal(
        wv_freeze.stamp(out, _protocol(repo), repo),
        [f"{BUILDER}: the frozen block holds no lean_builder_sha256"],
    )
    verify(not out.exists())


def test_stamp_records_the_lean_builder_hash_and_binds_the_run_folder_to_it(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "runs"
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])
    saved = json.loads((out / wv_freeze.EXPERIMENT).read_text(encoding="utf-8"))
    verify_equal(saved["lean_builder_sha256"], wv_freeze.sha256_file(_builder(repo)))
    _builder(repo).write_text("L = 4\n", encoding="utf-8")
    found = wv_freeze.stamp(out, _protocol(repo), repo)
    verify_equal(len(found), 1)
    verify(
        found[0].startswith("lean_builder_sha256: the run folder holds attempts of another value")
    )
