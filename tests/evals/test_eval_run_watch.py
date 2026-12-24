"""Live watch view for scripts/eval/eval-agent-vs-baseline.py (issue #8322).

The tests drive the runner between two polls, by replacing the watcher's sleep.
"""

from __future__ import annotations

import json
import os
import sys
import types
from dataclasses import replace
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
_MODULE_NAME = "eval_agent_vs_baseline_watch_under_test"

_path_added = str(EVAL_DIR) not in sys.path
if _path_added:
    sys.path.insert(0, str(EVAL_DIR))
try:
    _loader = SourceFileLoader(_MODULE_NAME, str(EVAL_DIR / "eval-agent-vs-baseline.py"))
    cli_mod = types.ModuleType(_MODULE_NAME)
    cli_mod.__file__ = _loader.path
    sys.modules[_MODULE_NAME] = cli_mod
    _loader.exec_module(cli_mod)
finally:
    if _path_added and str(EVAL_DIR) in sys.path:
        sys.path.remove(str(EVAL_DIR))

watch_mod = cli_mod.run_watch
SONNET = "claude-sonnet-4-6"
HAIKU = "claude-haiku-4-5"
RUN_ID = "live-1"


def _result(outcome: str = "success", *, category: str | None = None, text: str = "IDENTIFY."):
    success = outcome == "success"
    return cli_mod.APICallResult(
        outcome=outcome,
        raw_response=text if success else None,
        tokens_in=1000 if success else 0,
        tokens_out=100 if success else 0,
        latency_ms=1.0,
        error_category=category,
        attempts=2,
    )


class _Adapter:
    """Adapter stub that runs a hook before it returns each scripted result."""

    def __init__(self, result_for):
        self._result_for = result_for
        self._calls = 0

    def call_model(self, **_kwargs):
        self._calls += 1
        return self._result_for(self._calls)


def _record(**changes):
    base = cli_mod.RunRecord(
        fixture_id="F001",
        variant="agent",
        run_index=0,
        model_id=SONNET,
        prompt_sha="p",
        prompt_ref="r",
        fixture_sha="f",
        raw_response="IDENTIFY.",
        assertions=[
            cli_mod.AssertionResult(
                kind=cli_mod.AssertionKind.VERDICT,
                pattern=None,
                expected_value="IDENTIFY",
                passed=True,
                extracted="IDENTIFY",
            )
        ],
        outcome="success",
        latency_ms=1.0,
        tokens_in=1000,
        tokens_out=100,
        error_category=None,
        attempts=2,
    )
    return replace(base, **changes)


class _Harness(NamedTuple):
    monkeypatch: pytest.MonkeyPatch
    capsys: pytest.CaptureFixture[str]
    fixtures: Path
    run_dir: Path
    report: Path

    def produce(self, result_for, *extra: str, run_flag: str = "--run-id") -> int:
        adapter = _Adapter(result_for)
        self.monkeypatch.setattr(cli_mod, "AnthropicAPIAdapter", lambda **_: adapter)
        argv = ["--agent", "security", "--fixtures", str(self.fixtures), "--n-runs", "1"]
        return cli_mod.main([*argv, run_flag, RUN_ID, *extra])

    def watch(self, *steps, extra: tuple[str, ...] = ()) -> int:
        """Run the watcher, with one step between polls, then detach.

        Returns:
            The watcher's exit code.
        """
        pending = iter(steps)

        def next_step(_seconds):
            step = next(pending, None)
            if step is None:
                raise KeyboardInterrupt
            step()

        with self.monkeypatch.context() as patch:
            patch.setattr("time.sleep", next_step)
            return cli_mod.main(["--agent", "security", "--watch", RUN_ID, *extra])

    def output(self) -> str:
        return self.capsys.readouterr().out

    def rows(self) -> list[list[str]]:
        lines = [line.split() for line in self.output().splitlines()]
        return [line for line in lines if line and line[0].startswith("claude-")]

    def status(self) -> dict:
        return json.loads((self.run_dir / "watch.json").read_text(encoding="utf-8"))


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    agents_dir = tmp_path / "templates" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "security.shared.md").write_text("security agent prompt", encoding="utf-8")
    spike = tmp_path / "evals" / "security-spike"
    harness = _Harness(
        monkeypatch=monkeypatch,
        capsys=capsys,
        fixtures=spike / "fixtures",
        run_dir=spike / "runs" / RUN_ID,
        report=spike / "reports" / RUN_ID / "REPORT.md",
    )
    harness.fixtures.mkdir(parents=True)
    fixture = {
        "schemaVersion": 1,
        "id": "F001",
        "input": "Review this input",
        "provenance": "synthetic",
        "assertions": [{"kind": "verdict", "expected_value": "IDENTIFY"}],
        "tags": ["cwe-22"],
    }
    (harness.fixtures / "F001.json").write_text(json.dumps(fixture), encoding="utf-8")
    monkeypatch.setattr(cli_mod, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("EVAL_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-watch-test")
    return harness


def test_score_and_cost_show_while_the_run_is_active(run):
    seen: list[list[list[str]]] = []

    def watch_between_calls(call: int):
        # The second call starts after the first record is on disk.
        if call > 1:
            expect_equal(run.watch(), cli_mod.EXIT_INTERRUPTED)
            seen.append(run.rows())
            expect(not run.report.exists(), "the report exists before the run ended")
        return _result()

    expect_equal(run.produce(watch_between_calls), cli_mod.EXIT_OK)

    expect_equal(seen, [[[SONNET, "1", "100.0%", "$0.004500"]]])


def test_view_refreshes_until_the_report_path(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()

    def start():
        status.start(run.run_dir, run.report, has_records=False)

    def first_task():
        status.bill("usd")
        persistence.write_record(_record())

    def second_task():
        persistence.write_record(_record(variant="baseline", outcome="error"))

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
    persistence.write_record(_record())
    real_read_status = watch_mod.read_status

    def end_run_then_read(*paths):
        # A watcher that read the records first would now miss this one.
        persistence.write_record(_record(variant="baseline"))
        status.finish(cli_mod.EXIT_OK)
        return real_read_status(*paths)

    run.monkeypatch.setattr(watch_mod, "read_status", end_run_then_read)

    expect_equal(run.watch(), cli_mod.EXIT_OK)

    expect_equal([row[1] for row in run.rows()], ["2"])


def test_each_model_gets_its_own_row(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    status.bill("usd")
    persistence.write_record(_record())
    persistence.write_record(_record(fixture_id="F002", model_id=HAIKU, outcome="error"))
    persistence.write_record(_record(fixture_id="F003", model_id="claude-unpriced"))

    run.watch()

    expect_equal(
        run.rows(),
        [
            [HAIKU, "1", "0.0%", "$0.001500"],
            [SONNET, "1", "100.0%", "$0.004500"],
            ["claude-unpriced", "1", "100.0%", "unknown"],
        ],
    )


def test_request_billed_run_shows_attempts_and_no_dollars(run):
    expect_equal(run.produce(lambda _: _result(), "--provider", "claude-cli"), cli_mod.EXIT_OK)
    run.output()

    expect_equal(run.watch(), cli_mod.EXIT_OK)

    out = run.output()
    expect("2.00 requests" in out, out)
    expect("$" not in out, out)


@pytest.mark.parametrize(
    ("category", "expected"), [("auth", cli_mod.EXIT_AUTH), ("server", cli_mod.EXIT_LOGIC)]
)
def test_failed_run_ends_the_watch_with_its_exit_code(run, category, expected):
    rc = run.produce(lambda _: _result("error", category=category))
    expect_equal(rc, expected)
    run.output()

    expect_equal(run.watch(), expected)

    captured = run.capsys.readouterr()
    expect("Report:" not in captured.out, captured.out)
    expect(f"exited with code {expected}" in captured.err, captured.err)


def test_crash_and_interrupt_also_end_the_watch(run):
    for error, expected in ((ValueError, cli_mod.EXIT_LOGIC), (KeyboardInterrupt, 130)):

        def fail(_call, error=error):
            raise error

        with pytest.raises(error):
            run.produce(fail)
        # A watcher that detaches also returns 130, so check what was published.
        expect_equal(run.status()["exit_code"], expected)
        expect_equal(run.watch(), expected)


def test_resume_without_new_calls_keeps_the_recorded_billing(run):
    run.produce(lambda _: _result())
    expect_equal(
        run.produce(lambda _: _result(), "--provider", "claude-cli", run_flag="--resume"),
        cli_mod.EXIT_OK,
    )
    run.output()

    run.watch()

    expect_equal(run.rows(), [[SONNET, "2", "100.0%", "$0.004500"]])


def test_resume_on_another_transport_shows_unknown_cost(run):
    run.produce(lambda call: _result() if call == 1 else _result("error", category="server"))
    expect_equal(
        run.produce(lambda _: _result(), "--provider", "claude-cli", run_flag="--resume"),
        cli_mod.EXIT_OK,
    )
    run.output()

    run.watch()

    expect_equal(run.rows(), [[SONNET, "2", "100.0%", "unknown"]])


def test_failed_resume_does_not_offer_the_earlier_report(run):
    run.produce(lambda _: _result())
    expect(run.report.exists(), "the first run wrote no report")
    fixture = run.fixtures / "F001.json"
    changed = json.loads(fixture.read_text(encoding="utf-8")) | {"input": "Changed input"}
    fixture.write_text(json.dumps(changed), encoding="utf-8")
    rc = run.produce(lambda _: _result(), run_flag="--resume")
    expect_equal(rc, cli_mod.EXIT_CONFIG)
    run.output()

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)

    expect("Report:" not in run.output(), "the watcher printed a stale report path")


@pytest.mark.parametrize(
    ("report_json", "expected", "cost"),
    [
        ('{"cost_basis": "usd"}', 0, "$0.004500"),
        ('{"cost_basis": "usd", "recommendation": "halt-due-to-flakiness"}', 1, "$0.004500"),
        ('{"cost_basis": "usd", "recommendation": "form-factor-invalid"}', 1, "$0.004500"),
        ('{"spend_ceiling": {"incomplete": true}, "error_count": 1}', 1, "unknown"),
        ('{"spend_ceiling": {"incomplete": true}, "error_count": 0}', 0, "unknown"),
        ('{"spend_ceiling": {"incomplete": false}, "error_count": 1}', 0, "unknown"),
    ],
)
def test_run_without_a_status_file_is_read_from_its_report(run, report_json, expected, cost):
    cli_mod.RunPersistence(run.run_dir).write_record(_record())
    run.report.parent.mkdir(parents=True)
    run.report.with_name("report.json").write_text(report_json, encoding="utf-8")
    run.report.write_text("# Report\n", encoding="utf-8")

    expect_equal(run.watch(), expected)

    out = run.output()
    expect(cost in out, out)
    expect(f"Report: {run.report}" in out, out)


@pytest.mark.parametrize("report_json", [None, "{", "[]"])
def test_unreadable_report_of_an_older_run_is_a_config_error(run, report_json):
    run.report.parent.mkdir(parents=True)
    run.report.write_text("# Report\n", encoding="utf-8")
    if report_json is not None:
        run.report.with_name("report.json").write_text(report_json, encoding="utf-8")

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)

    expect("report.json" in run.capsys.readouterr().err, "the error does not name the report")


@pytest.mark.parametrize("name", ["runs.jsonl", "watch.json"])
def test_run_file_that_cannot_open_is_a_config_error(run, name):
    (run.run_dir / name).mkdir(parents=True)

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("runs.jsonl", b"{\n"),
        ("runs.jsonl", b"\xff\n"),
        ("runs.jsonl", b'{"schemaVersion": 99}\n'),
        ("runs.jsonl", b'{"schemaVersion": []}\n'),
        ("runs.jsonl", b'{"schemaVersion": true}\n'),
        ("watch.json", b"\xff"),
        ("watch.json", b"{"),
        ("watch.json", b"[]"),
        ("watch.json", b"{}"),
        ("watch.json", b'{"cost_basis": "usd", "report_written": false, "exit_code": true}'),
        ("watch.json", b'{"cost_basis": "usd", "report_written": false, "exit_code": -1}'),
        ("watch.json", b'{"cost_basis": "usd", "report_written": false, "exit_code": 900}'),
    ],
)
def test_unreadable_run_is_a_config_error(run, name, content):
    run.run_dir.mkdir(parents=True)
    (run.run_dir / name).write_bytes(content)

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)

    expect(str(run.run_dir) in run.capsys.readouterr().err, "the error does not name the run")


def test_unreadable_status_does_not_stop_a_resume(run):
    status_path = run.run_dir / "watch.json"
    run.produce(lambda _: _result("error", category="server"))
    status_path.write_text("{", encoding="utf-8")
    expect_equal(run.produce(lambda _: _result(), run_flag="--resume"), cli_mod.EXIT_OK)
    expect_equal(run.status()["cost_basis"], "unknown")

    status_path.unlink()
    status_path.mkdir()
    expect_equal(run.produce(lambda _: _result(), run_flag="--resume"), cli_mod.EXIT_OK)
    expect_equal(run.capsys.readouterr().err.count("billing unit is unknown"), 2)


def test_failed_status_write_does_not_stop_a_paid_run(run):
    real_replace = os.replace

    def refuse_status(source, target):
        if Path(target).name == "watch.json":
            raise OSError(28, "No space left on device")
        real_replace(source, target)

    run.monkeypatch.setattr("os.replace", refuse_status)

    expect_equal(run.produce(lambda _: _result()), cli_mod.EXIT_OK)

    expect("cannot follow this run" in run.capsys.readouterr().err, "no warning")
    expect(run.report.exists(), "the run wrote no report")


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
    adapter = _Adapter(lambda _: _result())
    run.monkeypatch.setattr(cli_mod, "AnthropicAPIAdapter", lambda **_: adapter)

    rc = cli_mod.main(["--agent", "security", "--fixtures", str(run.fixtures), "--pilot", "1"])

    expect_equal(rc, cli_mod.EXIT_OK)
    expect(not run.run_dir.parent.exists(), "the pilot wrote under runs/")


def test_control_characters_do_not_reach_the_terminal(run):
    persistence = cli_mod.RunPersistence(run.run_dir)
    persistence.write_record(_record(model_id="claude-\x1b[2Jx"))

    run.watch()

    expect("\x1b" not in run.output(), "an escape sequence reached the terminal")


@pytest.mark.parametrize(("method", "name"), [("read_text", "watch.json"), ("open", "runs.jsonl")])
def test_watcher_waits_for_a_file_the_runner_replaces(run, method, name):
    run.produce(lambda _: _result())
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
