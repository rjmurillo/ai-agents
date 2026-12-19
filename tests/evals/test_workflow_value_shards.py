"""Tests for the fixture folder layout of evals/workflow_value/wv_fixture.py.

A fixture is a folder with `fixture.json` and the part files `files-<n>.json`. Each file
stays under the file size limit of the repository. No git, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_fixture_parts as parts
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"
MAX_SHARD_LINES = 300
MIN_PARTS = 2


SAMPLE: Doc = fx.load("duration")


def test_save_puts_only_the_file_trees_in_the_part_files(tmp_path: Path) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    paths = parts.part_paths(tmp_path / "mini")
    verify(len(paths) >= MIN_PARTS)
    for path in paths:
        verify_equal(set(json.loads(path.read_text(encoding="utf-8"))), {"base_files", "pr_files"})
    trees = parts.load_parts(tmp_path / "mini")
    rest = json.loads((tmp_path / "mini" / "fixture.json").read_text(encoding="utf-8"))
    verify(not set(rest) & set(trees))
    verify_equal({**rest, **trees}, SAMPLE)


def test_load_merges_the_shards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    verify_equal(fx.load("mini"), SAMPLE)


def test_load_rejects_a_field_that_is_in_two_shards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    shard = tmp_path / "mini" / "fixture.json"
    shard.write_text(json.dumps({"name": "mini", "base_files": {}}), encoding="utf-8")
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    with pytest.raises(HarnessError, match="two shards"):
        fx.load("mini")


@pytest.mark.parametrize("body", ["not json", "[1]"])
def test_load_rejects_a_bad_part(
    body: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    (tmp_path / "mini" / "files-1.json").write_text(body, encoding="utf-8")
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    with pytest.raises(HarnessError, match=r"files-1\.json"):
        fx.load("mini")


def test_load_rejects_a_folder_with_no_part(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    for path in parts.part_paths(tmp_path / "mini"):
        path.unlink()
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    with pytest.raises(HarnessError, match="no part file"):
        fx.load("mini")


def test_load_rejects_a_missing_fixture_shard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    (tmp_path / "mini" / "fixture.json").unlink()
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    with pytest.raises(HarnessError, match=r"fixture\.json"):
        fx.load("mini")


def test_names_skips_a_folder_with_no_fixture_shard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx.save(SAMPLE, tmp_path / "b")
    fx.save(SAMPLE, tmp_path / "a")
    (tmp_path / "junk").mkdir()
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    verify_equal(fx.names(), ["a", "b"])


def test_every_shipped_shard_is_under_the_file_size_limit() -> None:
    sizes = {
        str(p.relative_to(EVAL_DIR)): len(p.read_text(encoding="utf-8").splitlines())
        for p in (EVAL_DIR / "fixtures").glob("*/*.json")
    }
    verify_equal(sum(n.endswith("fixture.json") for n in sizes), len(fx.names()))
    verify(sum(n.endswith("files-1.json") for n in sizes) == len(fx.names()))
    verify_equal({name: n for name, n in sizes.items() if n > MAX_SHARD_LINES}, {})
