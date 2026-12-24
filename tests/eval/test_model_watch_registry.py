"""Tests for model_watch_registry.py: registry, catalog, detection, metric paths (issue #8325)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    REPO,
    catalog,
    corpus_entry,
    mw,
    mwr,
    no_fetch,
    registry_dict,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from model_watch_registry import JsonObject


def test_valid_registry_parses(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    expect_equal(reg.known_models, frozenset({"claude-opus-5-5"}))
    expect_equal(reg.corpora[0].args, ("--split", "heldout"))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"catalog_url": "http://example.test/api.json"}, "https"),
        ({"corpora": [corpus_entry(runner="../evil.py")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(runner="scripts/eval/sub/x.py")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(prepare_fetch=["refs/heads/main; rm"])]}, "invalid entries"),
        ({"corpora": [corpus_entry(auto_run="yes")]}, "auto_run"),
        ({"corpora": [corpus_entry(metrics={"x": "a..b"})]}, "dotted"),
        ({"corpora": [corpus_entry(metrics={})]}, "non-empty"),
        ({"corpora": [corpus_entry(), corpus_entry()]}, "duplicate"),
        ({"corpora": [corpus_entry(corpus_id="Bad Id")]}, "slug"),
        ({"corpora": ["not an object"]}, "object"),
        ({"corpora": []}, "at least one"),
        ({"known_models": ["Claude Opus"]}, "invalid entries"),
        ({"known_models": "claude-opus-5-5"}, "list of strings"),
        ({"known_models": None}, "list of strings"),
        ({"corpora": [corpus_entry(args=None)]}, "args must be a list of strings"),
        ({"corpora": [corpus_entry(auto_run=1)]}, "auto_run"),
        ({"providers": "anthropic"}, "providers must be a list"),
        ({"providers": [{"name": "a", "catalog_key": "a", "model_pattern": "("}]}, "compile"),
    ],
)
def test_invalid_registry_is_config_error(tmp_path: Path, change: JsonObject, message: str) -> None:
    with pytest.raises(mwr.WatchError, match=message) as info:
        mwr.load_registry(write_registry(tmp_path, registry_dict() | change))
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)


def test_unreadable_registry_is_config_error(tmp_path: Path) -> None:
    bad = tmp_path / "registry.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(mwr.WatchError, match="cannot read") as info:
        mwr.load_registry(bad)
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)


def test_registry_cli_reports_valid_and_invalid_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = write_registry(tmp_path, registry_dict())
    expect_equal(mwr.main([str(good)]), 0)
    expect("1 corpora, 1 known models" in capsys.readouterr().out, "valid registry summary")
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    expect_equal(mwr.main([str(bad)]), 2)


def test_https_source_uses_fetch() -> None:
    expect_equal(
        mwr.load_catalog("https://x.test/a.json", fetch=lambda _url: b'{"a": {}}'), {"a": {}}
    )


def test_fetch_error_is_unavailable_not_empty() -> None:
    def boom(url: str) -> bytes:
        raise OSError(url)

    with pytest.raises(mwr.WatchError, match="UNAVAILABLE") as info:
        mwr.load_catalog("https://x.test/a.json", fetch=boom)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)


def test_non_https_scheme_is_refused() -> None:
    with pytest.raises(mwr.WatchError, match="https"):
        mwr.load_catalog("http://x.test/a.json", fetch=no_fetch)


def test_fetch_url_refuses_plain_http() -> None:
    with pytest.raises(mwr.WatchError, match="must be https"):
        mwr.fetch_url("http://x.test/a.json")


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b"\xff\xfe"])
def test_malformed_body_is_external_error(body: bytes) -> None:
    with pytest.raises(mwr.WatchError):
        mwr.load_catalog("https://x.test/a.json", fetch=lambda _url: body)


def test_oversized_body_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mwr, "MAX_CATALOG_BYTES", 4)
    with pytest.raises(mwr.WatchError, match="larger"):
        mwr.load_catalog("https://x.test/a.json", fetch=lambda _url: b'{"a": 1}')


def test_detect_returns_new_ids_in_the_family_oldest_first(tmp_path: Path) -> None:
    data = catalog(
        **{
            "claude-opus-5-5": "2026-09-22",
            "claude-sonnet-5-6": "2026-12-21",
            "claude-haiku-5-6": "2026-12-01",
            "claude-haiku-4-5-20251001": "2025-10-15",
            "claude-instant-2": "2026-12-22",
            "claude-opus-5-6;rm": "2026-12-22",
        }
    )
    found = mwr.detect(
        mwr.load_registry(write_registry(tmp_path, registry_dict())), data, handled=set()
    )
    expect_equal([m.model for m in found], ["claude-haiku-5-6", "claude-sonnet-5-6"])
    expect_equal(found[0].name, "CLAUDE-HAIKU-5-6")


def test_detect_skips_models_with_a_watch_issue(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    expect_equal(
        mwr.detect(reg, catalog(**{"claude-opus-5-6": "2026-12-21"}), handled={"claude-opus-5-6"}),
        [],
    )


def test_detect_fails_closed_on_a_missing_provider(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    with pytest.raises(mwr.WatchError, match="no models"):
        mwr.detect(reg, {"openai": {"models": {"gpt-6": {}}}}, handled=set())


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"a": {"b": 2}}, 2.0),
        ({"a": {"b": 0.5}}, 0.5),
        ({"a": {}}, None),
        ({"a": {"b": "1"}}, None),
        ({"a": {"b": False}}, None),
        ({"a": {"b": True}}, None),
        ({"a": {"b": None}}, None),
        ({"a": [1]}, None),
    ],
)
def test_metric_at_reads_only_numbers(data: JsonObject, expected: float | None) -> None:
    expect_equal(mwr.metric_at(data, "a.b"), expected)


def test_shipped_registry_loads_and_every_baseline_metric_resolves() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    for corpus in reg.corpora:
        expect((REPO / corpus.runner).is_file(), f"runner missing: {corpus.runner}")
        try:
            mw.read_baseline(corpus, REPO)
        except mwr.CorpusError as exc:
            pytest.fail(f"{corpus.id}: {exc.reason}")
