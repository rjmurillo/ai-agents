"""Tests for model_watch.py: plan, live re-run and diff, issues, opt out (issue #8325)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    mw,
    mwc,
    mwrep,
    no_fetch,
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

    from model_watch_registry import RunResult

NEW = catalog(**{"claude-opus-5-5": "2026-09-22", "claude-opus-5-6": "2026-12-21"})
NONE_NEW = catalog(**{"claude-opus-5-5": "2026-09-22"})
FETCH_ONE = ["git", "fetch", "--quiet", "origin", "refs/pull/12/head"]
LIST_ISSUES = ["gh", "issue", "list", "--label", "model-release-benchmark", "--state", "all"]


def test_no_new_model_exits_zero_and_reports_none(tmp_path: Path) -> None:
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NONE_NEW, run=run), 0)
    expect_equal(read_report(tmp_path)["new_models"], [])
    expect("No new model" in read_markdown(tmp_path), "empty report says so")
    expect_equal(run.calls, [])


def test_dry_run_plans_and_reports_not_run(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=run), 0)
    row = rows_of(tmp_path)[0]
    expect_equal((row["status"], row["planned_calls"]), ("NOT RUN", 4))
    runner_args = [
        "scripts/eval/eval_alpha.py",
        "--split",
        "heldout",
        "--model",
        "claude-opus-5-6",
        "--dry-run",
    ]
    expect_equal(run.calls, [[sys.executable, *runner_args]])
    expect_equal(run.timeouts, [mwc.DRY_RUN_TIMEOUT_S])


def test_opted_out_corpus_runs_nothing(tmp_path: Path) -> None:
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict([corpus_entry(auto_run=False)]), NEW, run=run), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "OPTED OUT")
    expect_equal(run.calls, [])


def test_failed_dry_run_is_failed_and_exits_one(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=StubRun(Canned(dry_rc=2))), 1)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED")
    expect("corpus ref missing" in row["reason"], "dry-run stderr reaches the report")


@pytest.mark.parametrize(
    "out", ["planning...", '{"planned_calls": 0}', '{"planned_calls": true}', "[1]"]
)
def test_dry_run_without_planned_calls_is_failed(tmp_path: Path, out: str) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=StubRun(Canned(dry_out=out))), 1)
    expect("no planned_calls" in rows_of(tmp_path)[0]["reason"], "missing count is a failure")


def test_baseline_without_the_metric_is_failed_before_any_call(tmp_path: Path) -> None:
    path = tmp_path / "evals" / "alpha" / "baseline.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"aggregate": {"caught": {"rate": True}}}), encoding="utf-8")
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=run), 1)
    expect("lacks metrics: caught" in rows_of(tmp_path)[0]["reason"], "names the missing metric")
    expect_equal(run.calls, [])


def test_missing_baseline_is_failed(tmp_path: Path) -> None:
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=StubRun()), 1)
    expect("baseline unreadable" in rows_of(tmp_path)[0]["reason"], "missing file is a failure")


def test_live_run_diffs_against_the_baseline(tmp_path: Path) -> None:
    write_baseline(tmp_path, rate=0.25)
    run = StubRun(Canned(live_rate=0.5))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 0)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "RAN")
    expect_equal(row["diff"], [{"metric": "caught", "baseline": 0.25, "new": 0.5, "delta": 0.25}])
    expect("--entries" not in run.calls[-1], "a full run carries no smoke subset")
    expect_equal(run.timeouts[-1], mwc.LIVE_TIMEOUT_S)
    expect(
        "caught 0.2500 -> 0.5000 (0.2500)" in read_markdown(tmp_path), "diff reaches the markdown"
    )


def test_smoke_appends_the_subset_and_is_labelled(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", "--smoke", run=run), 0)
    expect_equal(run.calls[-1][-2:], ["--entries", "A1"])
    expect_equal(rows_of(tmp_path)[0]["status"], "SMOKE")
    expect("not the score" in read_markdown(tmp_path), "smoke rows carry the caveat")


def test_smoke_without_live_is_config_error(tmp_path: Path) -> None:
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--smoke", run=StubRun()), 2)


def test_live_env_opt_in_runs_like_the_flag(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(environ={mw.LIVE_ENV: " True "})
    expect_equal(run_main(tmp_path, registry_dict(), NEW, run=run), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")
    expect(read_report(tmp_path)["live"], "report records live mode")


@pytest.mark.parametrize("value", ["", "false", "1", "yes"])
def test_live_env_other_values_stay_dry(tmp_path: Path, value: str) -> None:
    write_baseline(tmp_path)
    expect_equal(
        run_main(tmp_path, registry_dict(), NEW, run=StubRun(environ={mw.LIVE_ENV: value})), 0
    )
    expect_equal(rows_of(tmp_path)[0]["status"], "NOT RUN")


def test_report_is_appended_to_the_job_summary(tmp_path: Path) -> None:
    summary = tmp_path / "summary.md"
    summary.write_text("earlier step\n", encoding="utf-8")
    run = StubRun(environ={mwrep.SUMMARY_ENV: str(summary)})
    expect_equal(run_main(tmp_path, registry_dict(), NONE_NEW, run=run), 0)
    text = summary.read_text(encoding="utf-8")
    expect(
        text.startswith("earlier step\n# Model release benchmarks"), "appends after earlier steps"
    )
    expect("No new model" in text, "summary holds the report")


@pytest.mark.parametrize(
    ("live_rc", "live_rate", "reason"), [(2, 0.5, "credentials"), (0, None, "no readable")]
)
def test_live_failure_is_failed_and_exits_one(
    tmp_path: Path, live_rc: int, live_rate: float | None, reason: str
) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(live_rc=live_rc, live_rate=live_rate))
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 1)
    expect(reason in rows_of(tmp_path)[0]["reason"], f"reason names {reason}")


class GarbageRun(StubRun):
    """A live run that exits 0 but writes a results file that is not JSON."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, then corrupt the live results file.

        Returns:
            The StubRun result.
        """
        result = super().__call__(argv, timeout_s)
        if "--output" in argv:
            Path(argv[argv.index("--output") + 1]).write_text("{", encoding="utf-8")
        return result


def test_live_output_that_is_not_json_is_failed(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=GarbageRun()), 1)
    expect("no readable results" in rows_of(tmp_path)[0]["reason"], "bad JSON is a failure")


def test_prepare_fetch_runs_once_per_corpus_across_models(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    two_new = catalog(**{"claude-opus-5-6": "2026-12-21", "claude-sonnet-5-6": "2026-12-21"})
    run = StubRun()
    registry = registry_dict([corpus_entry(prepare_fetch=["refs/pull/12/head"])])
    expect_equal(run_main(tmp_path, registry, two_new, run=run), 0)
    expect_equal([c for c in run.calls if c[0] == "git"], [FETCH_ONE])


def test_failed_prepare_fetch_is_failed_and_skips_the_dry_run(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(fetch_rc=128))
    registry = registry_dict([corpus_entry(prepare_fetch=["refs/pull/12/head"])])
    expect_equal(run_main(tmp_path, registry, NEW, run=run), 1)
    expect(
        "git fetch exit 128" in rows_of(tmp_path)[0]["reason"], "fetch failure reaches the report"
    )
    expect_equal(run.calls, [FETCH_ONE])


def test_unavailable_catalog_exits_three(tmp_path: Path) -> None:
    reg = write_registry(tmp_path, registry_dict())
    argv = ["--registry", str(reg), "check", "--catalog", str(tmp_path / "missing.json")]
    expect_equal(mw.main([*argv, "--out-dir", str(tmp_path / "out")], StubRun(), no_fetch, {}), 3)


def test_default_catalog_comes_from_the_registry(tmp_path: Path) -> None:
    reg = write_registry(tmp_path, registry_dict())
    seen: list[str] = []

    def fetch(url: str) -> bytes:
        seen.append(url)
        return json.dumps(NONE_NEW).encode()

    argv = ["--registry", str(reg), "check", "--out-dir", str(tmp_path / "o")]
    expect_equal(mw.main(argv, StubRun(), fetch, {}), 0)
    expect_equal(seen, ["https://example.test/api.json"])


def test_existing_watch_issue_suppresses_the_model(tmp_path: Path) -> None:
    titles = [{"title": "Model release benchmarks: claude-opus-5-6"}, {"title": "unrelated"}]
    run = StubRun(Canned(gh_list=json.dumps(titles)))
    expect_equal(
        run_main(tmp_path, registry_dict(), NEW, "--file-issues", "--repo", "o/r", run=run), 0
    )
    expect_equal(read_report(tmp_path)["new_models"], [])
    expect_equal(run.calls, [[*LIST_ISSUES, "--limit", "1000", "--json", "title", "--repo", "o/r"]])


def test_new_model_files_one_issue_with_the_report(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=run), 0)
    gh = [c for c in run.calls if c[0] == "gh"]
    expect_equal(
        [c[1:3] for c in gh],
        [["issue", "list"], ["issue", "list"], ["label", "create"], ["issue", "create"]],
    )
    create = gh[-1]
    expect_equal(create[create.index("--title") + 1], "Model release benchmarks: claude-opus-5-6")
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    expect("| `alpha` | NOT RUN | 4 |" in body, "issue body holds the plan row")


@pytest.mark.parametrize(
    "gh", [Canned(gh_rc=1), Canned(gh_list="nope"), Canned(gh_list='[{"x": 1}]')]
)
def test_gh_failure_or_malformed_list_exits_three(tmp_path: Path, gh: Canned) -> None:
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--file-issues", run=StubRun(gh)), 3)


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
