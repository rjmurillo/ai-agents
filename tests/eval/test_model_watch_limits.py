"""Tests for model_watch.py catalog limits: a local source is read at most one byte past the cap."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.eval.model_watch_helpers import mwcat, mwr
from tests.lib.expectations import expect_equal


def test_a_local_catalog_over_the_cap_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mwcat, "MAX_CATALOG_BYTES", 7)
    big = tmp_path / "big.json"
    big.write_text('{"a": 1' + " " * 100_000 + "}", encoding="utf-8")
    with pytest.raises(mwr.WatchError, match="larger than 7 bytes") as info:
        mwcat.load_catalog(str(big))
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)


def test_a_local_catalog_exactly_at_the_cap_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mwcat, "MAX_CATALOG_BYTES", 8)
    exact = tmp_path / "exact.json"
    exact.write_text('{"a": 1}', encoding="utf-8")
    expect_equal(mwcat.load_catalog(str(exact)), {"a": 1})


@pytest.mark.skipif(not Path("/dev/zero").exists(), reason="needs an endless local file")
def test_an_endless_local_source_is_cut_at_the_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mwcat, "MAX_CATALOG_BYTES", 4)
    with pytest.raises(mwr.WatchError, match="larger than 4 bytes"):
        mwcat.load_catalog("/dev/zero")
