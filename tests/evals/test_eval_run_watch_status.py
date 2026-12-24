"""How --watch learns that a run ended, and in which billing unit (issue #8322)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.evals.run_watch_harness import (
    SONNET,
    cli_mod,
    make_harness,
    record,
    result,
    watch_mod,
)
from tests.lib.expectations import expect, expect_equal

_REAL_REPLACE = os.replace


def _refuse_status(source, target):
    if Path(target).name == "watch.json":
        raise OSError(28, "No space left on device")
    _REAL_REPLACE(source, target)


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    return make_harness(tmp_path, monkeypatch, capsys)


def test_crash_and_interrupt_also_end_the_watch(run):
    for error, expected in ((ValueError, cli_mod.EXIT_LOGIC), (KeyboardInterrupt, 130)):

        def fail(_call, error=error):
            raise error

        with pytest.raises(error):
            run.produce(fail)
        # A watcher that detaches also returns 130, so check what was published.
        expect_equal(run.status()["exit_code"], expected)
        expect_equal(run.watch(), expected)


def test_unusable_provider_metadata_ends_the_watch_with_the_external_code(run):
    def fail(_call):
        raise cli_mod.MalformedProviderMetadataError

    expect_equal(run.produce(fail), cli_mod.EXIT_EXTERNAL)

    expect_equal(run.watch(), cli_mod.EXIT_EXTERNAL)


def test_billing_unit_is_published_before_the_record_it_describes(run):
    seen: list[str] = []
    real_write = cli_mod.RunPersistence.write_record

    def write_record(persistence, entry):
        seen.append(run.status()["cost_basis"])
        real_write(persistence, entry)

    run.monkeypatch.setattr(cli_mod.RunPersistence, "write_record", write_record)

    run.produce(lambda _: result())

    expect_equal(seen, ["usd", "usd"])


def test_billing_unit_is_published_again_after_a_failed_write(run):
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    with run.monkeypatch.context() as patch:
        patch.setattr("os.replace", _refuse_status)
        status.bill("usd")
    expect_equal(run.status()["cost_basis"], None)

    status.bill("usd")

    expect_equal(run.status()["cost_basis"], "usd")


def test_resume_without_new_calls_keeps_the_recorded_billing(run):
    run.produce(lambda _: result())
    expect_equal(
        run.produce(lambda _: result(), "--provider", "claude-cli", run_flag="--resume"),
        cli_mod.EXIT_OK,
    )
    run.output()

    run.watch()

    expect_equal(run.rows(), [[SONNET, "2", "100.0%", "$0.004500"]])


def test_resume_on_another_transport_shows_unknown_cost(run):
    run.produce(lambda call: result() if call == 1 else result("error", category="server"))
    expect_equal(
        run.produce(lambda _: result(), "--provider", "claude-cli", run_flag="--resume"),
        cli_mod.EXIT_OK,
    )
    run.output()

    run.watch()

    expect_equal(run.rows(), [[SONNET, "2", "100.0%", "unknown"]])


def test_resume_of_records_with_no_known_billing_shows_unknown_cost(run):
    run.produce(lambda call: result() if call == 1 else result("error", category="server"))
    (run.run_dir / "watch.json").unlink()
    expect(not run.report.exists(), "a halted run wrote a report")
    expect_equal(run.produce(lambda _: result(), run_flag="--resume"), cli_mod.EXIT_OK)
    run.output()

    run.watch()

    expect_equal(run.rows(), [[SONNET, "2", "100.0%", "unknown"]])


def test_resume_offers_the_report_it_wrote_again(run):
    run.produce(lambda _: result())
    os.utime(run.report, (0, 0))
    expect_equal(run.produce(lambda _: result(), run_flag="--resume"), cli_mod.EXIT_OK)
    run.output()

    expect_equal(run.watch(), cli_mod.EXIT_OK)

    expect_equal(run.output().splitlines()[-1], f"Report: {run.report}")


def test_failed_resume_does_not_offer_the_earlier_report(run):
    run.produce(lambda _: result())
    expect(run.report.exists(), "the first run wrote no report")
    fixture = run.fixtures / "F001.json"
    changed = json.loads(fixture.read_text(encoding="utf-8")) | {"input": "Changed input"}
    fixture.write_text(json.dumps(changed), encoding="utf-8")
    rc = run.produce(lambda _: result(), run_flag="--resume")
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
    cli_mod.RunPersistence(run.run_dir).write_record(record())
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
        ("watch.json", b"\xff"),
        ("watch.json", b"{"),
        ("watch.json", b"[]"),
        ("watch.json", b"{}"),
    ],
)
def test_unreadable_run_is_a_config_error(run, name, content):
    run.run_dir.mkdir(parents=True)
    (run.run_dir / name).write_bytes(content)

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)

    expect(str(run.run_dir) in run.capsys.readouterr().err, "the error does not name the run")


@pytest.mark.parametrize(
    "wrong",
    [
        {"schemaVersion": 2},
        {"schemaVersion": True},
        {"exit_code": True},
        {"exit_code": -1},
        {"exit_code": 256},
        {"exit_code": "0"},
        {"report_written": 1},
        {"cost_basis": 1},
    ],
)
def test_status_with_a_wrong_value_is_a_config_error(run, wrong):
    status = watch_mod.RunStatus()
    status.start(run.run_dir, run.report, has_records=False)
    status.finish(cli_mod.EXIT_OK)
    expect_equal(run.watch(), cli_mod.EXIT_OK)
    changed = json.dumps(run.status() | wrong)
    (run.run_dir / "watch.json").write_text(changed, encoding="utf-8")

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)


@pytest.mark.parametrize("version", [99, 2.0, [], True])
def test_journal_with_an_unknown_schema_is_a_config_error(run, version):
    expect_equal(run.produce(lambda _: result()), cli_mod.EXIT_OK)
    journal = run.run_dir / "runs.jsonl"
    # Every other field stays valid, so only the version can be refused.
    records = map(json.loads, journal.read_text(encoding="utf-8").splitlines())
    changed = [json.dumps(entry | {"schemaVersion": version}) + "\n" for entry in records]
    journal.write_text("".join(changed), encoding="utf-8")

    expect_equal(run.watch(), cli_mod.EXIT_CONFIG)
    expect_equal(run.produce(lambda _: result(), run_flag="--resume"), cli_mod.EXIT_CONFIG)


def test_resume_of_a_run_that_recorded_nothing_shows_the_new_billing(run):
    run.produce(lambda _: result("error", category="auth"))
    code = run.produce(lambda _: result(), "--provider", "claude-cli", run_flag="--resume")
    expect_equal(code, cli_mod.EXIT_OK)

    expect_equal(run.status()["cost_basis"], "requests")


def test_highest_exit_code_is_read(run):
    run.run_dir.mkdir(parents=True)
    status = {"schemaVersion": 1, "cost_basis": None, "report_written": False, "exit_code": 255}
    (run.run_dir / "watch.json").write_text(json.dumps(status), encoding="utf-8")

    expect_equal(run.watch(), 255)


def test_unreadable_status_does_not_stop_a_resume(run):
    status_path = run.run_dir / "watch.json"
    run.produce(lambda _: result("error", category="server"))
    status_path.write_text("{", encoding="utf-8")
    expect_equal(run.produce(lambda _: result(), run_flag="--resume"), cli_mod.EXIT_OK)
    expect_equal(run.status()["cost_basis"], "unknown")

    status_path.unlink()
    status_path.mkdir()
    expect_equal(run.produce(lambda _: result(), run_flag="--resume"), cli_mod.EXIT_OK)
    expect_equal(run.capsys.readouterr().err.count("billing unit is unknown"), 2)


def test_failed_status_write_does_not_stop_a_paid_run(run):
    run.monkeypatch.setattr("os.replace", _refuse_status)

    expect_equal(run.produce(lambda _: result()), cli_mod.EXIT_OK)

    expect("cannot follow this run" in run.capsys.readouterr().err, "no warning")
    expect(run.report.exists(), "the run wrote no report")
