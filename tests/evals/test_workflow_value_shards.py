"""Tests for the two-shard fixture layout of evals/workflow-value/wv_fixture.py.

A fixture is a folder with `fixture.json` and `files.json`. Each shard stays
under the file size limit of the repository. No git, no network.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"wv_shards_test_{name}", EVAL_DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses looks the module up by name
    spec.loader.exec_module(module)
    return module


fx = _load("wv_fixture")
SAMPLE: dict[str, Any] = fx.load("duration")


class TestShards:
    def test_save_puts_only_the_file_trees_in_the_files_shard(self, tmp_path: Path) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        trees = json.loads((tmp_path / "mini" / "files.json").read_text(encoding="utf-8"))
        rest = json.loads((tmp_path / "mini" / "fixture.json").read_text(encoding="utf-8"))
        assert set(trees) == {"base_files", "pr_files"}
        assert not set(rest) & set(trees)
        assert {**rest, **trees} == SAMPLE

    def test_load_merges_the_shards(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        assert fx.load("mini") == SAMPLE

    def test_load_rejects_a_field_that_is_in_two_shards(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fx.save(SAMPLE, tmp_path / "mini")
        (tmp_path / "mini" / "files.json").write_text('{"name": "other"}', encoding="utf-8")
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        with pytest.raises(fx.FixtureError, match="two shards"):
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
        with pytest.raises(fx.FixtureError, match="files.json"):
            fx.load("mini")

    def test_names_skips_a_folder_with_no_fixture_shard(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fx.save(SAMPLE, tmp_path / "b")
        fx.save(SAMPLE, tmp_path / "a")
        (tmp_path / "junk").mkdir()
        monkeypatch.setattr(fx, "FIXTURES", tmp_path)
        assert fx.names() == ["a", "b"]

    def test_every_shipped_shard_is_under_the_file_size_limit(self) -> None:
        sizes = {
            str(p.relative_to(EVAL_DIR)): len(p.read_text(encoding="utf-8").splitlines())
            for p in (EVAL_DIR / "fixtures").glob("*/*.json")
        }
        assert len(sizes) == 2 * len(fx.names())
        assert {name: n for name, n in sizes.items() if n > 500} == {}
