"""Tests for model_watch.py subcommands: auto-runs, forced ids, and report re-rendering."""

from __future__ import annotations

import importlib
import json
import sys
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    EVAL_DIR,
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    mw,
    mwrep,
    no_fetch,
    read_markdown,
    read_report,
    registry_dict,
    run_main,
    write_baseline,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

NEW = catalog(**{"claude-opus-5-5": "2026-09-22", "claude-opus-5-6": "2026-12-21"})


def test_forced_model_reruns_without_the_catalog_or_a_second_issue(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(
        Canned(gh_list=json.dumps([{"title": "Model release benchmarks: claude-opus-5-6"}]))
    )
    reg = write_registry(tmp_path, registry_dict())
    argv = [
        "--registry",
        str(reg),
        "check",
        "--model",
        "claude-opus-5-6",
        "--live",
        "--file-issues",
    ]
    argv += ["--root", str(tmp_path), "--out-dir", str(tmp_path / "out")]
    expect_equal(mw.main(argv, run, no_fetch, {}), 0)
    model = read_report(tmp_path)["new_models"][0]
    expect_equal((model["model"], model["issue"]), ("claude-opus-5-6", "existing"))
    expect_equal(model["corpora"][0]["status"], "RAN")
    expect_equal([c[1:3] for c in run.calls if c[0] == "gh"], [["issue", "list"]])


@pytest.mark.parametrize("model", ["gpt-6", "claude-opus-5-6;rm", "Claude-Opus-5-6"])
def test_forced_model_outside_the_family_is_config_error(tmp_path: Path, model: str) -> None:
    reg = write_registry(tmp_path, registry_dict())
    argv = ["--registry", str(reg), "check", "--model", model, "--out-dir", str(tmp_path / "o")]
    expect_equal(mw.main(argv, StubRun(), no_fetch, {}), 2)


def test_auto_runs_lists_each_corpus_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reg = write_registry(
        tmp_path, registry_dict([corpus_entry(), corpus_entry("beta", auto_run=False)])
    )
    expect_equal(mw.main(["--registry", str(reg), "auto-runs"]), 0)
    lines = capsys.readouterr().out.splitlines()
    expect_equal([line.split("\t")[:2] for line in lines], [["alpha", "on"], ["beta", "off"]])


def test_auto_runs_off_then_on_edits_only_that_corpus(tmp_path: Path) -> None:
    reg = write_registry(tmp_path, registry_dict([corpus_entry(), corpus_entry("beta")]))
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "off", "beta"]), 0)
    data = json.loads(reg.read_text(encoding="utf-8"))
    expect_equal([c["auto_run"] for c in data["corpora"]], [True, False])
    expect_equal(data["known_models"], ["claude-opus-5-5"])
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "on", "beta"]), 0)
    expect(json.loads(reg.read_text(encoding="utf-8"))["corpora"][1]["auto_run"], "beta is on")


@pytest.mark.parametrize("argv", [["auto-runs", "off", "nope"], ["auto-runs", "off"]])
def test_auto_runs_bad_target_is_config_error(tmp_path: Path, argv: list[str]) -> None:
    reg = write_registry(tmp_path, registry_dict())
    expect_equal(mw.main(["--registry", str(reg), *argv]), 2)


def test_run_command_returns_the_exit_code_and_output() -> None:
    result = mw.run_command([sys.executable, "-c", "import sys; print('out'); sys.exit(3)"], 30)
    expect_equal((result.returncode, result.stdout.strip()), (3, "out"))


def test_report_cli_rerenders_a_saved_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=StubRun()), 0)
    capsys.readouterr()
    expect_equal(mwrep.main([str(tmp_path / "out" / "report.json")]), 0)
    expect_equal(capsys.readouterr().out, read_markdown(tmp_path))


@pytest.mark.parametrize("args", [[], ["missing.json"], ["bad.json"]])
def test_report_cli_refuses_a_missing_or_bad_report(tmp_path: Path, args: list[str]) -> None:
    (tmp_path / "bad.json").write_text('{"checked_at": "x"}', encoding="utf-8")
    expect_equal(mwrep.main([str(tmp_path / a) for a in args]), 2)


def test_importing_the_helpers_does_not_leave_the_eval_dir_on_sys_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in [n for n in sys.modules if n.startswith("model_watch")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.delitem(sys.modules, "tests.eval.model_watch_helpers")
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != str(EVAL_DIR)])
    fresh = importlib.import_module("tests.eval.model_watch_helpers")
    expect(str(EVAL_DIR) not in sys.path, "the helper import left scripts/eval on sys.path")
    expect(hasattr(fresh.mw, "main"), "the modules still imported")
