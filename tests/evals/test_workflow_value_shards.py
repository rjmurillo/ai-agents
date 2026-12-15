"""Tests for the two-shard fixture layout of evals/workflow_value/wv_fixture.py.

A fixture is a folder with `fixture.json` and `files.json`. Each shard stays
under the file size limit of the repository. No git, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require, require_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"


SAMPLE: Doc = fx.load("duration")


class TestShards:
    def test_save_puts_only_the_file_trees_in_the_files_shard(self, tmp_path: Path) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        trees = json.loads((tmp_path / "mini" / "files.json").read_text(encoding="utf-8"))
        rest = json.loads((tmp_path / "mini" / "fixture.json").read_text(encoding="utf-8"))
        require_equal(set(trees), {"base_files", "pr_files"})
        require(not set(rest) & set(trees))
        require_equal({**rest, **trees}, SAMPLE)

    def test_load_merges_the_shards(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        require_equal(fx.load("mini"), SAMPLE)

    def test_load_rejects_a_field_that_is_in_two_shards(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        (tmp_path / "mini" / "files.json").write_text('{"name": "other"}', encoding="utf-8")
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        with pytest.raises(HarnessError, match="two shards"):
            fx.load("mini")

    @pytest.mark.parametrize("body", ["", "not json", "[1]"])
    def test_load_rejects_a_missing_or_bad_shard(
        self, body: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        shard = tmp_path / "mini" / "files.json"
        shard.unlink()
        if body:
            shard.write_text(body, encoding="utf-8")
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        with pytest.raises(HarnessError, match="files.json"):
            fx.load("mini")

    def test_names_skips_a_folder_with_no_fixture_shard(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fx.save(SAMPLE, tmp_path / "b")
        fx.save(SAMPLE, tmp_path / "a")
        (tmp_path / "junk").mkdir()
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        require_equal(fx.names(), ["a", "b"])

    def test_every_shipped_shard_is_under_the_file_size_limit(self) -> None:
        sizes = {
            str(p.relative_to(EVAL_DIR)): len(p.read_text(encoding="utf-8").splitlines())
            for p in (EVAL_DIR / "fixtures").glob("*/*.json")
        }
        require_equal(len(sizes), 2 * len(fx.names()))
        require_equal({name: n for name, n in sizes.items() if n > 500}, {})
