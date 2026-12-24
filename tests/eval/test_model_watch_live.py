"""Tests for model_watch.py live runs: the cap, the budget, missing metrics, children, runners."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    REPO,
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    mw,
    mwc,
    mwr,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from model_watch_registry import Corpus, JsonObject

WORKFLOW = REPO / ".github" / "workflows" / "model-release-benchmarks.yml"
README = REPO / "evals" / "model-watch" / "README.md"
ONE = catalog(**{"claude-opus-5-6": "2026-12-21"})
ERRORS = ["aggregate.errors"]
SHIPPED = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY).corpora
DEFER_REASON = "live cap of 1 model per run; the next run picks it up"
THREE_NEW = catalog(**{"claude-opus-5-6": "2026-12-21", "claude-sonnet-5-6": "2026-12-22"})
THREE_NEW["anthropic"]["models"]["claude-haiku-5-6"] = {"name": "undated"}


def models_run(run: StubRun) -> set[str]:
    return {c[c.index("--model") + 1] for c in run.calls if "--model" in c}


def test_live_cap_runs_the_oldest_model_and_defers_the_rest(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    argv = ("--live", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), THREE_NEW, *argv, run=run), 0)
    models = read_report(tmp_path)["new_models"]
    expect_equal(
        [m["model"] for m in models], ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-6"]
    )
    expect_equal([m["corpora"][0]["status"] for m in models], ["RAN", "DEFERRED", "DEFERRED"])
    expect_equal(rows_of(tmp_path, 1)[0]["reason"], DEFER_REASON)
    expect_equal(models_run(run), {"claude-opus-5-6"})
    titles = [c[c.index("--title") + 1] for c in run.calls if c[:3] == ["gh", "issue", "create"]]
    expect_equal(titles, ["Model release benchmarks: claude-opus-5-6"])
    expect("DEFERRED" in read_markdown(tmp_path), "DEFERRED renders like any status")


def test_deferred_models_do_not_turn_the_exit_red(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), THREE_NEW, "--live", run=run), 0)
    expect_equal(rows_of(tmp_path, 1)[0]["status"], "DEFERRED")


def test_dry_runs_under_the_plan_cap_are_not_deferred(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), THREE_NEW, run=StubRun()), 0)
    statuses = [rows_of(tmp_path, i)[0]["status"] for i in range(3)]
    expect_equal(statuses, ["NOT RUN"] * 3)


def test_forced_models_are_not_capped(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    forced = ("--live", "--model", "claude-opus-5-6", "--model", "claude-sonnet-5-6")
    expect_equal(run_main(tmp_path, registry_dict(), THREE_NEW, *forced, run=run), 0)
    expect_equal([rows_of(tmp_path, i)[0]["status"] for i in range(2)], ["RAN", "RAN"])


def budget_s() -> int:
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    live_and_dry = len(SHIPPED) * (mwc.LIVE_TIMEOUT_S + mwc.DRY_RUN_TIMEOUT_S)
    return live_and_dry + fetches * mwc.FETCH_TIMEOUT_S


def test_live_budget_fits_the_job_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    job_s = int(found.group(1)) * 60
    expect(budget_s() < job_s, f"one live model needs {budget_s()}s, the job allows {job_s}s")


def test_plan_budget_fits_the_job_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    planned = mw.MAX_PLANNED_MODELS_PER_RUN * len(SHIPPED) * mwc.DRY_RUN_TIMEOUT_S
    need = planned + fetches * mwc.FETCH_TIMEOUT_S
    expect(need < int(found.group(1)) * 60, f"a capped planning run needs {need}s")


def test_job_budget_constant_matches_the_workflow_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    expect_equal(mwc.JOB_BUDGET_S, int(found.group(1)) * 60)
    expect_equal(mwc.JOB_RESERVE_S, 15 * 60)
    expect(
        mwc.live_budget_s(SHIPPED) + mwc.JOB_RESERVE_S < mwc.JOB_BUDGET_S,
        "one live model plus the reserve fits the job timeout",
    )


def plan_budget_s() -> int:
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    planned = mw.MAX_PLANNED_MODELS_PER_RUN * len(SHIPPED) * mwc.DRY_RUN_TIMEOUT_S
    return planned + fetches * mwc.FETCH_TIMEOUT_S


@pytest.mark.parametrize("path", [README, WORKFLOW], ids=["readme", "workflow"])
def test_prose_states_the_planning_sum_and_the_reserve(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    planning = re.search(r"[Pp]lanning[\s#]+takes[\s#]+at[\s#]+most[\s#]+(\d+)[\s#]+min", text)
    reserve = re.search(r"reserve[\s#]+of[\s#]+(\d+)[\s#]+min", text)
    if planning is None or reserve is None:
        pytest.fail(f"{path.name} does not state the planning sum and the reserve")
    expect_equal(int(planning.group(1)), plan_budget_s() // 60)
    expect_equal(int(reserve.group(1)), mwc.JOB_RESERVE_S // 60)


def test_runtime_live_budget_matches_the_prose_budget() -> None:
    expect_equal(mwc.live_budget_s(SHIPPED), budget_s())


@pytest.mark.parametrize("path", [README, WORKFLOW], ids=["readme", "workflow"])
def test_budget_prose_states_the_computed_minutes(path: Path) -> None:
    found = re.search(r"costs at most (\d+) min", path.read_text(encoding="utf-8"))
    if found is None:
        pytest.fail(f"{path.name} does not state the budget")
    expect_equal(int(found.group(1)), budget_s() // 60)


@pytest.mark.parametrize(
    "live_json",
    ['{"aggregate": {}}', '{"aggregate": {"caught": {"rate": true}}}', "[]"],
)
def test_a_metric_missing_in_the_new_result_is_failed(tmp_path: Path, live_json: str) -> None:
    write_baseline(tmp_path, rate=0.25)
    run = StubRun(Canned(live_json=live_json))
    expect_equal(
        run_main(
            tmp_path,
            registry_dict(),
            catalog(**{"claude-opus-5-6": "2026-12-21"}),
            "--live",
            run=run,
        ),
        1,
    )
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED")
    expect_equal(row["reason"], "metric aggregate.caught.rate missing in the new result")
    expect_equal(row["diff"], [{"metric": "caught", "baseline": 0.25, "new": None, "delta": None}])


def test_run_command_puts_the_timeout_message_last() -> None:
    result = mw.run_command([sys.executable, "-c", "import time; time.sleep(5)"], 1)
    expect_equal(result.returncode, -1)
    expect(result.stderr.endswith("timed out after 1s"), f"stderr ends {result.stderr[-40:]!r}")
    expect(mwr.tail_text(result.stderr * 100).endswith("timed out after 1s"), "tail keeps it")


def test_run_command_missing_binary_returns_minus_one() -> None:
    result = mw.run_command(["/nonexistent/model-watch-no-such-binary"], 5)
    expect_equal(result.returncode, -1)
    expect("cannot start" in result.stderr, "stderr names the failure")


@pytest.mark.parametrize("corpus", SHIPPED, ids=[c.id for c in SHIPPED])
def test_each_runner_parser_accepts_the_argv_model_watch_builds(corpus: Corpus) -> None:
    runner = importlib.import_module(Path(corpus.runner).stem)
    dry = [*corpus.args, "--model", "x", "--dry-run"]
    live = [*corpus.args, *corpus.smoke_args, "--model", "x", "--output", "p"]
    try:
        planned, ran = runner.parse_args(dry), runner.parse_args(live)
    except SystemExit:
        pytest.fail(f"{corpus.id}: {corpus.runner} rejected the argv model_watch builds")
    expect_equal((planned.model, planned.dry_run), ("x", True))
    expect_equal((ran.model, ran.output), ("x", "p"))


def error_corpus() -> JsonObject:
    return registry_dict([corpus_entry(error_paths=ERRORS)])


@pytest.mark.parametrize(
    ("errors", "reason"),
    [(2, "2 errored calls in the new result"), (0, None)],
)
def test_errored_calls_in_the_new_result_fail_the_row(
    tmp_path: Path, errors: int, reason: str | None
) -> None:
    write_baseline(tmp_path, rate=0.25)
    new = f'{{"aggregate": {{"caught": {{"rate": 0.5}}, "errors": {errors}}}}}'
    run = StubRun(Canned(live_json=new))
    expect_equal(run_main(tmp_path, error_corpus(), ONE, "--live", run=run), 1 if reason else 0)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED" if reason else "RAN")
    expect_equal(row.get("reason"), reason)
    expect_equal(row["diff"][0]["new"], 0.5)


def test_error_paths_are_summed_and_one_that_resolves_is_enough(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    cells = ["t.x.errors", "t.y.errors", "t.z.errors"]
    new = '{"aggregate": {"caught": {"rate": 0.5}}, "t": {"x": {"errors": 1}, "y": {"errors": 2}}}'
    registry = registry_dict([corpus_entry(error_paths=cells)])
    run = StubRun(Canned(live_json=new))
    expect_equal(run_main(tmp_path, registry, ONE, "--live", run=run), 1)
    expect_equal(rows_of(tmp_path)[0]["reason"], "3 errored calls in the new result")


def test_error_paths_that_resolve_nowhere_fail_the_row(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(live_json='{"aggregate": {"caught": {"rate": 0.5}}}'))
    expect_equal(run_main(tmp_path, error_corpus(), ONE, "--live", run=run), 1)
    expect_equal(rows_of(tmp_path)[0]["reason"], "no error_paths resolve in the new result")


def test_a_failed_row_renders_the_diff_then_the_reason(tmp_path: Path) -> None:
    write_baseline(tmp_path, rate=0.25)
    summary = tmp_path / "summary.md"
    run = StubRun(
        Canned(live_json='{"aggregate": {}}'), environ={"GITHUB_STEP_SUMMARY": str(summary)}
    )
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", run=run), 1)
    detail = "caught 0.2500 -> n/a (n/a). metric aggregate.caught.rate missing in the new result"
    expect(detail in read_markdown(tmp_path), "report.md shows the diff, then the reason")
    expect(detail in summary.read_text(encoding="utf-8"), "the job summary shows both")


def test_smoke_rows_are_not_filed(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    argv = ("--live", "--smoke", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *argv, run=run), 0)
    expect_equal(rows_of(tmp_path)[0]["status"], "SMOKE")
    expect_equal([c for c in run.calls if c[:3] == ["gh", "issue", "create"]], [])


def test_forced_model_ids_are_deduplicated_in_first_seen_order(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    ids = (
        "--model",
        "claude-sonnet-5-6",
        "--model",
        "claude-opus-5-6",
        "--model",
        "claude-sonnet-5-6",
    )
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *ids, run=run), 0)
    models = [m["model"] for m in read_report(tmp_path)["new_models"]]
    expect_equal(models, ["claude-sonnet-5-6", "claude-opus-5-6"])
    expect_equal(len([c for c in run.calls if "--dry-run" in c]), 2)


def test_a_stale_result_file_is_not_read_as_the_new_result(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    stale = tmp_path / "out" / "alpha--claude-opus-5-6.json"
    stale.parent.mkdir(parents=True)
    stale.write_text('{"aggregate": {"caught": {"rate": 0.9}}}', encoding="utf-8")
    run = StubRun(Canned(live_rate=None))
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", run=run), 1)
    expect("no readable results" in rows_of(tmp_path)[0]["reason"], "stale file was removed")


DEEP = "[" * 100_000
HUGE = "9" * 5_000


@pytest.mark.parametrize(
    ("canned", "reason"),
    [
        (Canned(dry_out=DEEP), "no planned_calls"),
        (Canned(dry_out='{"planned_calls": ' + HUGE + "}"), "no planned_calls"),
        (Canned(live_json=DEEP), "no readable results"),
        (Canned(live_json='{"a": ' + HUGE + "}"), "no readable results"),
    ],
)
def test_hostile_runner_json_is_a_failed_row_not_a_crash(
    tmp_path: Path, canned: Canned, reason: str
) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", run=StubRun(canned)), 1)
    expect(reason in rows_of(tmp_path)[0]["reason"], f"reason names {reason}")


@pytest.mark.parametrize("text", [DEEP, '{"a": ' + HUGE + "}"])
def test_hostile_baseline_json_is_a_failed_row_not_a_crash(tmp_path: Path, text: str) -> None:
    path = tmp_path / "evals" / "alpha" / "baseline.json"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    expect_equal(run_main(tmp_path, registry_dict(), ONE, run=StubRun()), 1)
    expect("baseline unreadable" in rows_of(tmp_path)[0]["reason"], "named in the row")
