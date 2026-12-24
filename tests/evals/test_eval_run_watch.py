"""Live view of eval-agent-vs-baseline.py --watch (issue #8322).

The tests drive the runner between two polls, by replacing the watcher's sleep.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

from tests.evals.run_watch_harness import (
    HAIKU,
    SONNET,
    Adapter,
    cli_mod,
    make_harness,
    record,
    result,
    watch_mod,
)
from tests.lib.expectations import expect, expect_equal


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    return make_harness(tmp_path, monkeypatch, capsys)


def test_score_and_cost_show_while_the_run_is_active(run):
    seen: list[list[list[str]]] = []

    def watch_between_calls(call: int):
        # The second call starts after the first record is on disk.
        if call > 1:
            expect_equal(run.watch(), cli_mod.EXIT_INTERRUPTED)
            seen.append(run.rows())
            expect(not run.report.exists(), "the report exists before the run ended")
        return result()

    expect_equal(run.produce(watch_between_calls), cli_mod.EXIT_OK)

    expect_equal(seen, [[[SONNET, "1", "100.0%", "$0.004500"]]])


def test_view_refreshes_until_the_report_path(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()

    def start():
        status.start(run.run_dir, run.report, has_records=False)

    def first_task():
        status.bill("usd")
        persistence.write_record(record())

    def second_task():
        persistence.write_record(record(variant="baseline", outcome="error"))

    def finish():
        run.report.parent.mkdir(parents=True)
        run.report.write_text("# Report\n", encoding="utf-8")
        status.finish(cli_mod.EXIT_OK)

    # The idle step changes nothing, so it must print nothing.
    rc = run.watch(start, first_task, lambda: None, second_task, finish)

    expect_equal(rc, cli_mod.EXIT_OK)
    lines = run.output().splitlines()
    expect(lines[0].startswith("Waiting for a task in "), f"first line: {lines[0]!r}")
    rows = [line.split() for line in lines if line.startswith("claude-")]
    expect_equal(
        rows,
        [[SONNET, "1", "100.0%", "$0.004500"], [SONNET, "2", "50.0%", "$0.004500"]],
    )
    expect_equal(lines[-1], f"Report: {run.report}")


def test_last_task_shows_when_the_run_ends_during_a_poll(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    status.bill("usd")
    persistence.write_record(record())
    real_read_status = watch_mod.read_status

    def end_run_then_read(*paths):
        # A watcher that read the records first would now miss this one.
        persistence.write_record(record(variant="baseline"))
        status.finish(cli_mod.EXIT_OK)
        return real_read_status(*paths)

    run.monkeypatch.setattr(watch_mod, "read_status", end_run_then_read)

    expect_equal(run.watch(), cli_mod.EXIT_OK)

    expect_equal([row[1] for row in run.rows()], ["2"])


@pytest.mark.parametrize(
    ("basis", "sonnet_cost"),
    # Sonnet costs $0.003 in and $0.015 out per 1K tokens.
    [("usd", "$0.009000"), ("requests", "3.00")],
)
def test_each_model_shows_the_mean_of_its_own_tasks(run, basis, sonnet_cost):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    status.bill(basis)
    passed = record().assertions[0]
    half = [passed, replace(passed, passed=False, extracted="OK")]
    persistence.write_record(record())
    persistence.write_record(record(fixture_id="F003", model_id=HAIKU, outcome="error"))
    persistence.write_record(
        record(fixture_id="F002", tokens_in=3000, tokens_out=300, attempts=4, assertions=half)
    )

    run.watch()

    printed = run.rows()
    expect_equal(len(printed), 2)
    rows = {row[0]: row[1:4] for row in printed}
    expect_equal(rows[SONNET], ["2", "75.0%", sonnet_cost])
    expect_equal(rows[HAIKU][:2], ["1", "0.0%"])


def test_model_without_a_rate_shows_unknown_cost(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    status.bill("usd")
    persistence.write_record(record(model_id="claude-unpriced"))

    run.watch()

    expect_equal(run.rows(), [["claude-unpriced", "1", "100.0%", "unknown"]])


def test_watch_refuses_a_run_id_that_leaves_the_runs_folder(run):
    with pytest.raises(SystemExit) as stopped:
        cli_mod.main(["--agent", "security", "--watch", "../live-1"])

    expect_equal(stopped.value.code, cli_mod.EXIT_CONFIG)
    expect("run" in run.capsys.readouterr().err, "the error does not name the run ID")


def test_view_is_flushed_before_the_watcher_sleeps(run):
    flushes: list[str] = []
    seen: list[int] = []
    run.monkeypatch.setattr(sys.stdout, "flush", lambda: flushes.append("flush"))

    run.watch(lambda: seen.append(len(flushes)))

    expect_equal(seen, [1])


def test_idle_watch_says_so_once_per_interval(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    interval = watch_mod.IDLE_NOTICE_POLLS
    idle = [lambda: None] * (interval - 10)

    # The task restarts the count, so the first interval passes in silence.
    run.watch(*idle, lambda: persistence.write_record(record()), *idle, *idle)

    notices = [line for line in run.capsys.readouterr().err.splitlines() if "no change" in line]
    expect_equal([line.split(" for ")[1].split(",")[0] for line in notices], ["5 minutes"])


def test_request_billed_run_shows_attempts_and_no_dollars(run):
    expect_equal(run.produce(lambda _: result(), "--provider", "claude-cli"), cli_mod.EXIT_OK)
    run.output()

    expect_equal(run.watch(), cli_mod.EXIT_OK)

    out, err = run.capsys.readouterr()
    expect_equal(err, "")
    expect("2.00 requests" in out, out)
    expect("$" not in out, out)
    expect_equal(out.splitlines()[-1], f"Report: {run.report}")


@pytest.mark.parametrize(
    ("category", "expected"), [("auth", cli_mod.EXIT_AUTH), ("server", cli_mod.EXIT_LOGIC)]
)
def test_failed_run_ends_the_watch_with_its_exit_code(run, category, expected):
    rc = run.produce(lambda _: result("error", category=category))
    expect_equal(rc, expected)
    run.output()

    expect_equal(run.watch(), expected)

    captured = run.capsys.readouterr()
    expect("Report:" not in captured.out, captured.out)
    expect("Waiting" not in captured.out, captured.out)
    expect(f"exited with code {expected}" in captured.err, captured.err)


@pytest.mark.parametrize(
    "extra",
    [
        ("--pilot", "1"),
        ("--ceiling-usd", "1"),
        ("--n-runs", "2"),
        ("--dry-run",),
        ("--resume", "other"),
        ("--model", HAIKU),
        ("--fixtures", "somewhere"),
    ],
)
def test_watch_refuses_producer_settings(run, extra):
    with pytest.raises(SystemExit) as refused:
        run.watch(extra=extra)

    expect_equal(refused.value.code, cli_mod.EXIT_CONFIG)
    expect(extra[0] in run.capsys.readouterr().err, f"the error does not name {extra[0]}")


def test_watch_does_not_write(run):
    expect_equal(run.watch(), cli_mod.EXIT_INTERRUPTED)

    expect(not run.run_dir.exists(), "the watcher created the run directory")


def test_pilot_publishes_no_status(run):
    adapter = Adapter(lambda _: result())
    run.monkeypatch.setattr(cli_mod, "AnthropicAPIAdapter", lambda **_: adapter)

    rc = cli_mod.main(["--agent", "security", "--fixtures", str(run.fixtures), "--pilot", "1"])

    expect_equal(rc, cli_mod.EXIT_OK)
    expect(not run.run_dir.parent.exists(), "the pilot wrote under runs/")


def test_control_characters_do_not_reach_the_terminal(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    persistence.write_record(record(model_id="claude-\x1b[2Jx"))

    run.watch()

    expect("\x1b" not in run.output(), "an escape sequence reached the terminal")


@pytest.mark.parametrize(("method", "name"), [("read_text", "watch.json"), ("open", "runs.jsonl")])
def test_watcher_waits_for_a_file_the_runner_replaces(run, method, name):
    run.produce(lambda _: result())
    # Windows `open` reports a busy file with no `winerror` code.
    busy = PermissionError(13, "in use")
    vars(busy).update(winerror=None)
    failures = [busy]
    real_method = getattr(Path, method)

    def busy_then_free(path, *args, **kwargs):
        if failures and path.name == name:
            raise failures.pop()
        return real_method(path, *args, **kwargs)

    run.monkeypatch.setattr(Path, method, busy_then_free)

    expect_equal(run.watch(lambda: None), cli_mod.EXIT_OK)
    expect_equal(failures, [])
