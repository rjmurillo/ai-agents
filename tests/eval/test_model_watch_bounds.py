"""Tests for model_watch.py bounds: spend gate, finite metrics, transport, escaping, scan, caps."""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    mw,
    mwc,
    mwr,
    mwrep,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_registry import RunResult

NEW = catalog(**{"claude-opus-5-6": "2026-12-21"})
TITLE = "Model release benchmarks: claude-opus-5-6"
RACED = "another run filed this model"
HOSTILE = "a | b @octocat `x`"
ESCAPED = "a \\| b @octocat 'x'"
PLAN_CAP_REASON = "plan cap of 5 models per run; the next run picks it up"
DIFFERS = "transport differs from baseline: delta is not a model-only change"
NOISE = "Each live row is one run with no noise floor."
NAN_TEXT = '{"aggregate": {"caught": {"rate": NaN}}}'


class RacingGate(StubRun):
    """The first `gh issue list` is empty; every later one holds the model's issue."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, with the issue appearing after the first list.

        Returns:
            The StubRun result, or an issue list from the second list on.
        """
        seen = sum(1 for call in self.calls if call[:3] == ["gh", "issue", "list"])
        result = super().__call__(argv, timeout_s)
        if list(argv)[:3] == ["gh", "issue", "list"] and seen >= 1:
            return mwr.RunResult(0, json.dumps([{"title": TITLE}]), "")
        return result


def live_calls(run: StubRun) -> list[list[str]]:
    return [call for call in run.calls if "--output" in call]


def creates(run: StubRun) -> list[list[str]]:
    return [call for call in run.calls if call[:3] == ["gh", "issue", "create"]]


def test_an_issue_filed_before_the_live_run_defers_the_model(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RacingGate()
    argv = ("--live", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, *argv, run=run), 0)
    expect_equal(live_calls(run), [])
    expect_equal(creates(run), [])
    row = rows_of(tmp_path)[0]
    expect_equal((row["status"], row["reason"]), ("DEFERRED", RACED))
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "existing")


def test_no_race_runs_live_and_reads_the_list_once_more(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", "--file-issues", run=run), 0)
    expect_equal(len(live_calls(run)), 1)
    lists = [call for call in run.calls if call[:3] == ["gh", "issue", "list"]]
    expect_equal(len(lists), 3)


def test_forced_model_skips_the_live_gate(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(gh_list=json.dumps([{"title": TITLE}])))
    forced = ("--live", "--model", "claude-opus-5-6")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, *forced, run=run), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")


@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), float("-inf"), True, False, "1", None, [1]]
)
def test_metric_at_rejects_what_is_not_a_finite_number(
    value: float | str | list[int] | None,
) -> None:
    expect(mwr.metric_at({"a": {"b": value}}, "a.b") is None, f"{value!r} is not a metric")


@pytest.mark.parametrize(("value", "want"), [(0, 0), (3, 3), (0.5, 0.5), (-2.5, -2.5)])
def test_metric_at_keeps_finite_numbers(value: float, want: float) -> None:
    expect_equal(mwr.metric_at({"a": {"b": value}}, "a.b"), want)


def test_nan_in_the_baseline_is_failed_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "evals" / "alpha" / "baseline.json"
    path.parent.mkdir(parents=True)
    path.write_text(NAN_TEXT, encoding="utf-8")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=StubRun()), 1)
    expect_equal(rows_of(tmp_path)[0]["status"], "FAILED")


@pytest.mark.parametrize("body", [NAN_TEXT, NAN_TEXT.replace("NaN", "Infinity")])
def test_a_non_finite_new_metric_is_failed(tmp_path: Path, body: str) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(live_json=body))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 1)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED")
    expect("claude-opus-5-6" not in row["reason"], "the reason names the metric, not the model")


def test_a_non_finite_error_count_is_failed(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    body = '{"aggregate": {"caught": {"rate": 0.5}, "errors": Infinity}}'
    registry = registry_dict([corpus_entry(error_paths=["aggregate.errors"])])
    run = StubRun(Canned(live_json=body))
    expect_equal(run_main(tmp_path, registry, NEW, "--live", run=run), 1)
    row = rows_of(tmp_path)[0]
    expect_equal(
        (row["status"], row["reason"]), ("FAILED", "no error_paths resolve in the new result")
    )


def test_default_transport_names_mirror_the_providers_module() -> None:
    providers = importlib.import_module("_providers")
    expect_equal(set(mwc.DEFAULT_TRANSPORT_NAMES), set(providers.DEFAULT_ANTHROPIC_NAMES))


@pytest.mark.parametrize(
    ("baseline", "env", "note"),
    [
        ("claude-cli", "", DIFFERS),
        (None, "", "baseline transport not recorded"),
        ("claude-cli", "bedrock", DIFFERS),
    ],
)
def test_a_transport_mismatch_is_named_on_the_row(
    tmp_path: Path, baseline: str | None, env: str, note: str
) -> None:
    write_baseline(tmp_path, provider=baseline)
    run = StubRun(environ={"EVAL_PROVIDER": env})
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 0)
    row = rows_of(tmp_path)[0]
    expect_equal(row["baseline_transport"], baseline or "not recorded")
    expect_equal(row["transport"], env or "anthropic")
    cells = [line for line in read_markdown(tmp_path).splitlines() if line.startswith("| `alpha`")]
    expect(cells[0].endswith(f"{note}` |"), f"detail ends with the note: {cells[0]}")


@pytest.mark.parametrize(
    ("baseline", "env"),
    [("anthropic-http", ""), ("claude-cli", "claude-cli"), ("Claude-API", "anthropic")],
)
def test_matching_transports_carry_no_warning(tmp_path: Path, baseline: str, env: str) -> None:
    write_baseline(tmp_path, provider=baseline)
    run = StubRun(environ={"EVAL_PROVIDER": env})
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 0)
    markdown = read_markdown(tmp_path)
    expect("transport: baseline" in markdown, "both transports are shown")
    expect(DIFFERS not in markdown and "not recorded" not in markdown, "no warning")


def test_live_sections_end_with_the_noise_floor_line(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=StubRun()), 0)
    section = read_markdown(tmp_path).split("## claude-opus-5-6")[1].strip()
    expect(section.endswith(NOISE), "the model section ends with the noise floor line")


def test_md_code_neutralizes_backticks_pipes_and_mentions() -> None:
    expect_equal(mwrep.md_code(HOSTILE), f"`{ESCAPED}`")
    expect_equal(mwrep.md_code(""), "")


def test_child_text_is_escaped_in_the_report_and_the_issue_body(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(live_rc=2, live_err=HOSTILE))
    argv = ("--live", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, *argv, run=run), 1)
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    for text in (read_markdown(tmp_path), body):
        expect(f"`live run exit 2: {ESCAPED}" in text, f"escaped inside a code span: {text[-300:]}")
        expect("`x`" not in text, "no raw backtick span survives")


def test_report_json_counts_catalog_ids_per_provider(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    data = catalog(**{"claude-opus-5-5": "2026-01-01", "claude-opus-5-6": "2026-12-21"})
    data["anthropic"]["models"]["gpt-x"] = {"name": "other"}
    expect_equal(run_main(tmp_path, registry_dict(), data, run=StubRun()), 0)
    counts = read_report(tmp_path)["providers"]
    expect_equal(counts, [{"provider": "anthropic", "catalog_ids": 3, "matched": 2}])
    line = "(anthropic: 2 of 3 ids in a pinned family)"
    expect(line in read_markdown(tmp_path), "report.md shows the scan evidence")


def test_a_family_that_matches_nothing_fails_closed_and_still_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    summary = tmp_path / "summary.md"
    run = StubRun(environ={mwrep.SUMMARY_ENV: str(summary)})
    other = catalog(**{"opus-6": "2026-12-21"})
    expect_equal(run_main(tmp_path, registry_dict(), other, run=run), 3)
    message = (
        "provider anthropic: model_pattern matched 0 catalog ids; "
        "the naming scheme may have changed"
    )
    captured = capsys.readouterr()
    expect(message in captured.out + captured.err, "the cause reaches the console")
    expect_equal(read_report(tmp_path)["error"], message)
    expect(f"Run stopped: `{message}`" in read_markdown(tmp_path), "report.md names the stop")
    expect(f"Run stopped: `{message}`" in summary.read_text(encoding="utf-8"), "summary too")


def test_an_unreadable_catalog_still_writes_the_reports(tmp_path: Path) -> None:
    reg = write_registry(tmp_path, registry_dict())
    argv = ["--registry", str(reg), "check", "--catalog", str(tmp_path / "missing.json")]
    code = mw.main([*argv, "--out-dir", str(tmp_path / "out")], StubRun(), None, {})
    expect_equal(code, 3)
    expect("error" in read_report(tmp_path), "report.json records the error")
    expect("Run stopped:" in read_markdown(tmp_path), "report.md names the stop")
    expect_equal(read_report(tmp_path)["new_models"], [])


def test_an_unreadable_issue_list_still_writes_the_reports(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(gh_rc=1))
    code = run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run)
    expect(code != 0, "the run fails")
    expect("error" in read_report(tmp_path), "report.json records the error")
    expect("Run stopped:" in read_markdown(tmp_path), "report.md names the stop")


def test_a_run_without_issue_filing_marks_each_model_none(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=StubRun()), 0)
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")


def seven() -> dict[str, dict[str, dict[str, dict[str, str]]]]:
    return catalog(**{f"claude-opus-9-{n}": f"2026-12-0{n}" for n in range(1, 8)})


def test_non_live_planning_is_capped_at_five_models(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), seven(), run=run), 0)
    models = read_report(tmp_path)["new_models"]
    expect_equal([m["model"] for m in models][:5], [f"claude-opus-9-{n}" for n in range(1, 6)])
    expect_equal([m["corpora"][0]["status"] for m in models], ["NOT RUN"] * 5 + ["DEFERRED"] * 2)
    expect_equal(rows_of(tmp_path, 6)[0]["reason"], PLAN_CAP_REASON)
    dry = [call for call in run.calls if "--dry-run" in call]
    expect_equal(len(dry), 5)


def test_forced_models_are_not_plan_capped(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    forced = tuple(arg for n in range(1, 8) for arg in ("--model", f"claude-opus-9-{n}"))
    expect_equal(run_main(tmp_path, registry_dict(), seven(), *forced, run=StubRun()), 0)
    statuses = [m["corpora"][0]["status"] for m in read_report(tmp_path)["new_models"]]
    expect_equal(statuses, ["NOT RUN"] * 7)


def test_auto_runs_writes_the_registry_in_one_step(tmp_path: Path) -> None:
    reg = write_registry(tmp_path, registry_dict())
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "off", "alpha"]), 0)
    saved = json.loads(reg.read_text(encoding="utf-8"))
    expect(not saved["corpora"][0]["auto_run"], "auto_run is now off")
    expect_equal([p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")], [])


def test_a_failed_registry_write_leaves_the_file_and_no_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg = write_registry(tmp_path, registry_dict())
    before = reg.read_text(encoding="utf-8")

    def boom(_src: Path, _dst: Path) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(mw.os, "replace", boom)
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "off", "alpha"]), 2)
    expect_equal(reg.read_text(encoding="utf-8"), before)
    expect_equal([p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")], [])
