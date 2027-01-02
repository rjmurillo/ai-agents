"""One process parses each version of the token cache once (ADR-104 pre-commit target)."""

from __future__ import annotations

import importlib.util
import json
from importlib.machinery import ModuleSpec, SourceFileLoader
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from types import ModuleType

SCRIPT = (
    Path(__file__).resolve().parents[3] / ".claude/skills/memory/scripts/count_memory_tokens.py"
)


@pytest.fixture
def counter(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    loader = SourceFileLoader("count_memory_tokens_cache_reads", str(SCRIPT))
    spec = ModuleSpec(loader.name, loader, origin=str(SCRIPT))
    spec.has_location = True
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    monkeypatch.setattr(module, "validate_path_no_traversal", Path)
    monkeypatch.setattr(module, "count_tokens", len)
    return module


@pytest.fixture
def memories(tmp_path: Path) -> list[Path]:
    paths = [tmp_path / f"{name}.md" for name in ("one", "two", "three")]
    for path in paths:
        path.write_text(path.stem, encoding="utf-8")
    return paths


def _count(counter: ModuleType, memories: list[Path], cache: Path) -> list[int]:
    return [counter.get_memory_token_count(path, cache) for path in memories]


def test_a_warm_cache_is_parsed_once_for_all_files(
    counter: ModuleType, memories: list[Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache.json"
    expected = _count(counter, memories, cache)
    parsed: list[Path] = []
    load = counter.load_cache

    def watched(path: Path) -> dict:
        parsed.append(path)
        return load(path)

    monkeypatch.setattr(counter, "load_cache", watched)
    monkeypatch.setattr(counter, "count_tokens", lambda _: pytest.fail("the cache was not used"))

    expect_equal(_count(counter, memories, cache), expected)
    expect_equal(parsed, [cache])


def test_a_changed_file_gets_a_new_count(
    counter: ModuleType, memories: list[Path], tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    _count(counter, memories, cache)
    memories[0].write_text("longer text", encoding="utf-8")

    expect_equal(_count(counter, memories, cache), [11, 3, 5])
    expect_equal(len(json.loads(cache.read_text(encoding="utf-8"))), 3)


def test_a_cache_that_another_process_wrote_is_read_again(
    counter: ModuleType, memories: list[Path], tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    _count(counter, memories, cache)
    entries = json.loads(cache.read_text(encoding="utf-8"))
    entries[str(memories[0])]["token_count"] = 4000
    cache.write_text(json.dumps(entries), encoding="utf-8")

    expect_equal(_count(counter, memories, cache), [4000, 3, 5])


def test_a_cache_that_is_not_json_is_built_again(
    counter: ModuleType, memories: list[Path], tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    cache.write_text("{broken", encoding="utf-8")

    expect_equal(_count(counter, memories, cache), [3, 3, 5])
    expect_equal(len(json.loads(cache.read_text(encoding="utf-8"))), 3)
