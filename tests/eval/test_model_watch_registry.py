"""Tests for model_watch_registry.py: registry, catalog, detection, metric paths (issue #8325)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    REPO,
    corpus_entry,
    mwc,
    mwr,
    mwv,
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
        ({"corpora": [corpus_entry(error_paths=["a..b"])]}, "invalid entries"),
        ({"corpora": [corpus_entry(error_paths="aggregate.errors")]}, "list of strings"),
        ({"known_models": ["claude-opus-5-5\n"]}, "invalid entries"),
        ({"corpora": [corpus_entry(runner="scripts/eval/x.py\n")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(corpus_id="ok\n")]}, "slug"),
        ({"corpora": [corpus_entry(metrics={"x": "a.b\n"})]}, "dotted"),
        ({"corpora": [corpus_entry(prepare_fetch=["refs/pull/1/head\n"])]}, "invalid entries"),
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
    expect_equal(mwv.metric_at(data, "a.b"), expected)


def test_shipped_registry_loads_and_every_baseline_metric_resolves() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    for corpus in reg.corpora:
        expect((REPO / corpus.runner).is_file(), f"runner missing: {corpus.runner}")
        try:
            mwc.read_baseline(corpus, REPO)
        except mwr.CorpusError as exc:
            pytest.fail(f"{corpus.id}: {exc.reason}")


def test_provider_pattern_is_ascii_only(tmp_path: Path) -> None:
    provider = {"name": "a", "catalog_key": "a", "model_pattern": r"^claude-opus-\d+$"}
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict(providers=[provider])))
    pattern = reg.providers[0].pattern
    expect(pattern.fullmatch("claude-opus-5") is not None, "ASCII digits match")
    expect(pattern.fullmatch("claude-opus-\u0665") is None, "Arabic-Indic digit refused")
    expect(pattern.fullmatch("claude-opus-5\n") is None, "trailing newline refused")


def test_parse_json_turns_hostile_input_into_value_error() -> None:
    for text in ("[" * 100_000, '{"a": ' + "9" * 5_000 + "}", "{"):
        with pytest.raises(ValueError, match=r".+"):
            mwr.parse_json(text)
    expect_equal(mwr.parse_json('{"a": [1]}'), {"a": [1]})


def test_shipped_error_paths_resolve_in_each_saved_baseline() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    with_paths = [corpus for corpus in reg.corpora if corpus.error_paths]
    carriers = {corpus.id for corpus in with_paths}
    expect(
        carriers >= {"code-review-catch-rate", "adr-review-catch-rate"}, f"error_paths: {carriers}"
    )
    for corpus in with_paths:
        baseline = mwr.parse_json((REPO / corpus.baseline).read_text(encoding="utf-8"))
        for path in corpus.error_paths:
            expect(
                mwv.metric_at(baseline, path) == 0,
                f"{corpus.id}: {path} is a count in the baseline",
            )


def test_shipped_adr_corpus_checks_errors_in_both_arms_it_runs() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    adr = next(corpus for corpus in reg.corpora if corpus.id == "adr-review-catch-rate")
    roles = ["analyst", "architect", "critic", "high-level-advisor", "independent-thinker"]
    roles.append("security")
    wanted = {f"table.{arm}.{role}.errors" for arm in ("assisted", "unassisted") for role in roles}
    expect(wanted <= set(adr.error_paths), f"missing: {sorted(wanted - set(adr.error_paths))}")


def test_shipped_heldout_corpus_matches_its_baseline_settings() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    heldout = next(c for c in reg.corpora if c.id == "third-party-review-gap-heldout")
    args = list(heldout.args)
    expect(args[args.index("--trials") + 1] == "2", f"trials: {args}")
    expect(args[args.index("--prompt-ref") + 1] == "c98e82b21", f"prompt ref: {args}")
