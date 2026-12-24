"""Tests for model_watch.py input and filesystem errors at its boundaries."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    StubRun,
    catalog,
    corpus_entry,
    mwcat,
    mwr,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import LiveBoom
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

OLD = "claude-opus-5-6"
ONE = catalog(**{OLD: "2026-12-21"})


@pytest.mark.parametrize("url", ["https://x.test:bad/a.json", "https://[x.test/a.json"])
def test_a_catalog_url_that_does_not_parse_is_an_external_error(url: str) -> None:
    with pytest.raises(mwr.WatchError, match="does not parse") as info:
        mwcat.fetch_url(url)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)


def test_an_old_result_that_cannot_be_removed_fails_only_its_row(tmp_path: Path) -> None:
    write_baseline(tmp_path, "alpha")
    write_baseline(tmp_path, "beta")
    (tmp_path / "out" / f"alpha--{OLD}.json").mkdir(parents=True)
    run = StubRun()
    registry = registry_dict([corpus_entry("alpha"), corpus_entry("beta")])
    run_main(tmp_path, registry, ONE, "--live", run=run)
    alpha, beta = rows_of(tmp_path)
    expect_equal((alpha["status"], beta["status"]), ("FAILED", "RAN"))
    reason = alpha.get("reason", "")
    expect("cannot remove the old result" in reason, f"reason: {reason}")


def test_an_out_dir_that_is_a_file_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    (tmp_path / "out").write_text("not a directory", encoding="utf-8")
    code = run_main(tmp_path, registry_dict(), ONE, run=StubRun())
    expect_equal(code, mwr.EXIT_CONFIG)
    expect("cannot use --out-dir" in capsys.readouterr().err, "the error names the out dir")


def test_a_report_that_cannot_be_written_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    (tmp_path / "out" / "report.json").mkdir(parents=True)
    code = run_main(tmp_path, registry_dict(), ONE, run=StubRun())
    expect_equal(code, mwr.EXIT_CONFIG)
    expect("cannot write the report" in capsys.readouterr().err, "the error names the report")


def test_a_failed_report_write_keeps_the_earlier_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    (tmp_path / "out" / "report.json").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="kaboom"):
        run_main(tmp_path, registry_dict(), ONE, "--live", "--file-issues", run=LiveBoom())
    expect("cannot write the report" in capsys.readouterr().err, "the write failure is named")
