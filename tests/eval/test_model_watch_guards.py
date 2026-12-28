"""Tests for model_watch.py fail-closed guards: the plain-id check and the credential deferral."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    KEY_ENV,
    StubRun,
    catalog,
    corpus_entry,
    mwc,
    mwr,
    mwt,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
    write_registry,
)
from tests.eval.model_watch_recorders import RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from model_watch_registry import Corpus

OLD = "claude-opus-5-6"
ONE = catalog(**{OLD: "2026-12-21"})
LIVE = ("--live", "--file-issues")
WARNING = (
    "::warning title=model-watch::live run needs EVAL_PROVIDER=claude-cli, or "
    "ANTHROPIC_API_KEY in the environment; "
    "new models were deferred"
)
TWO_CORPORA = registry_dict([corpus_entry("alpha"), corpus_entry("beta")])
HOSTILE_IDS = ["x;rm", "../etc/passwd", "a b", "claude-opus-5\n", ""]


def _corpus(tmp_path: Path) -> Corpus:
    return mwr.load_registry(write_registry(tmp_path, registry_dict())).corpora[0]


@pytest.mark.parametrize("model", HOSTILE_IDS)
def test_runner_argv_refuses_a_non_plain_id(tmp_path: Path, model: str) -> None:
    with pytest.raises(mwr.WatchError) as info:
        mwc.plan_corpus(_corpus(tmp_path), model, run_cmd=StubRun())
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)


@pytest.mark.parametrize("model", HOSTILE_IDS)
def test_a_live_run_checks_the_id_before_it_touches_the_output_path(
    tmp_path: Path, model: str
) -> None:
    run = StubRun()
    opts = mwc.CheckOptions(
        catalog="c",
        out_dir=tmp_path / "out",
        root=tmp_path,
        prepared={},
        live_gate=lambda _model: None,
        transport="anthropic",
        live=True,
        smoke=False,
        forced=(),
    )
    victim = tmp_path / "out" / "alpha--.json"
    victim.parent.mkdir()
    victim.write_text("keep", encoding="utf-8")
    with pytest.raises(mwr.WatchError) as info:
        mwc.run_corpus(_corpus(tmp_path), model, opts, run)
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)
    expect_equal(run.calls, [])
    expect_equal(victim.read_text(encoding="utf-8"), "keep")


def test_a_missing_key_defers_the_model_without_a_claim_or_a_spend(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ={KEY_ENV: "  "})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    row = rows_of(tmp_path)[0]
    expect_equal((row["status"], row["reason"]), ("DEFERRED", mwc.CREDENTIAL_REASON))
    expect_equal(run.bodies, [])
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")


def test_a_key_or_another_transport_does_not_defer(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")
    other = RecordingRun(environ={KEY_ENV: "", "EVAL_PROVIDER": "claude-cli"})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", run=other), 0)
    expect(rows_of(tmp_path)[0]["status"] != "DEFERRED", "a keyless CLI transport still runs")


def test_a_forced_rerun_and_a_smoke_run_ignore_the_missing_key(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    keyless = {KEY_ENV: ""}
    forced = StubRun(environ=keyless)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", "--model", OLD, run=forced), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")
    smoke = StubRun(environ=keyless)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", "--smoke", run=smoke), 0)
    expect(rows_of(tmp_path)[0]["status"] != "DEFERRED", "smoke is not deferred")


def test_the_warning_annotation_prints_once_and_only_for_a_credential_deferral(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path, "alpha")
    write_baseline(tmp_path, "beta")
    run_main(tmp_path, TWO_CORPORA, ONE, *LIVE, run=RecordingRun(environ={KEY_ENV: ""}))
    expect_equal(capsys.readouterr().out.splitlines().count(WARNING), 1)
    run_main(tmp_path, TWO_CORPORA, ONE, *LIVE, run=RecordingRun())
    expect(WARNING not in capsys.readouterr().out, "no warning when the key is set")
    forced = StubRun(environ={KEY_ENV: ""})
    run_main(tmp_path, TWO_CORPORA, ONE, "--live", "--model", OLD, run=forced)
    expect(WARNING not in capsys.readouterr().out, "no warning for a forced run")


def test_has_api_key_reads_only_the_environment() -> None:
    expect(not mwt.has_api_key({}), "unset is no key")
    expect(not mwt.has_api_key({KEY_ENV: "  "}), "blank is no key")
    expect(mwt.has_api_key({KEY_ENV: " k "}), "a value is a key")
