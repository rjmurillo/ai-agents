"""Tests for the state file, the record check and the record upgrade."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import TYPE_CHECKING, Any

import pytest

from scripts.factory import dispatcher_state as ds
from scripts.factory.dispatch_rules import EXCEPTION_FIELDS
from scripts.factory.loop_core import LoopError
from scripts.friction_judge import attempts
from tests.factory.dispatch_guard_helpers import failure, run_cycle, worker_read
from tests.factory.dispatcher_state_helpers import DISPATCHER, NOW, record_example, run
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import JsonObject, JsonValue

A = "a" * 40
# The first run of the guard adds these, so a record without them is valid.
GUARD_SECTIONS = ("issue_bounds", "guard_cycles")


def test_a_compact_file_stays_compact(state_file: Path) -> None:
    state_file.write_text(json.dumps(record_example()), encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    expect_equal(state_file.read_text(encoding="utf-8").count("\n"), 1)


def test_a_saved_ledger_body_does_not_grow(state_file: Path) -> None:
    """GitHub refuses a comment over 65,536 characters."""
    skipped = [{"reason": "already merged", "issues": list(range(500))}]
    state = {**record_example(), "skipped": skipped}
    rows = [f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}" for k, v in state.items()]
    text = "Ledger.\n\n```json\n{\n" + ",\n".join(rows) + "\n}\n```\n"
    state_file.write_text(text, encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    expect_equal(state_file.read_text(encoding="utf-8"), text)


def test_a_ledger_comment_body_keeps_its_text(state_file: Path) -> None:
    body = json.dumps(record_example(), separators=(",", ":"))
    text = f"Dispatcher state ledger.\n\n```json\n{body}\n```\n\nDo not edit.\n"
    state_file.write_text(text, encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    expect_equal(state_file.read_text(encoding="utf-8"), text)


def test_a_body_with_two_blocks_is_refused(state_file: Path) -> None:
    state_file.write_text("```json\n{}\n```\n```json\n{}\n```\n", encoding="utf-8")
    with pytest.raises(LoopError, match="cannot read the state file"):
        ds.load_state(state_file)


# --- check ------------------------------------------------------------------


def test_the_record_example_meets_the_schema_in_full() -> None:
    example = record_example()
    expect_equal(ds.check(example), ([], []))
    schema: Any = ds.load_schema()
    expect_equal(list(example), schema["required"])
    expect_equal([*example, *GUARD_SECTIONS], list(schema["properties"]))


def test_a_record_that_the_guard_wrote_meets_the_schema() -> None:
    launch = {"config_version": A, "launch_cycle": 1}
    workers = [{"issue": n, "thread_id": f"t{n}", **launch} for n in (6, 7, 8)]
    lost = {"issue": 9, "clientRequestId": "q", **launch}
    state: Any = {**record_example(), "active_workers": workers, "pending_launch": lost}
    ends = [
        {"kind": "ended", "issue": 6, "thread_id": "t6", "outcome": "stalled"},
        {"kind": "ended", "issue": 7, "thread_id": "t7", "outcome": "abandoned"},
    ]
    merge = {**ends[0], "outcome": "merged", "pr": 5, "head": A}
    failed = {"kind": "cycle_failed", "source": "gh", "error": "timeout"}
    reads = [worker_read(n) for n in (6, 7, 8)]
    for cycle, events in enumerate([[*ends, failure(1, issue=8), failed], [merge], []], 1):
        reply = failure(cycle, "no reply", issue=9, outcome="launch_unresolved")
        state, _ = run_cycle(state, cycle, events=[*events, reply], workers=reads)
        reads = [worker_read(8)]
        expect_equal(ds.check(state), ([], []))
    expect_equal([name for name in GUARD_SECTIONS if name not in state], [])
    expect_equal({row["issue"] for row in state["exceptions"]}, {None, 7, 9})
    expect(state["exceptions"][-1]["pending_launch"], "the lost launch is not in its exception")
    expect_equal([row["outcome"] for row in state["finished"]], ["merged", "abandoned"])


def test_the_schema_and_the_guard_agree_on_an_exception_row() -> None:
    fields: Any = ds.load_schema()["properties"]
    expect_equal(set(fields["exceptions"]["items"]["required"]), EXCEPTION_FIELDS)


def test_upgrade_leaves_the_counts_to_the_guard() -> None:
    """An empty ``issue_bounds`` hides the attempts that the first guard run counts."""
    state: Any = {"schema": "factory-dispatcher-state/v1"}
    added, left = ds.upgrade(state, history_checked=True)
    expect("exceptions" in added, repr(added))
    expect_equal(set(GUARD_SECTIONS) & {*added, *left, *state}, set())


def test_each_schema_default_is_the_record_shape_value() -> None:
    example = record_example()
    fields: Any = ds.load_schema()["properties"]
    defaults = {name: rule["default"] for name, rule in fields.items() if "default" in rule}
    expect_equal(defaults, {name: example[name] for name in defaults})


def test_the_schema_agrees_with_the_attempts_reader() -> None:
    fields: Any = ds.load_schema()["properties"]
    finished = fields["finished"]["items"]["properties"]
    expect_equal(fields["schema"]["const"], attempts.SCHEMA)
    expect_equal(set(finished["outcome"]["enum"]), set(attempts.OUTCOMES))
    for entry in (finished, fields["active_workers"]["items"]["properties"]):
        row = entry["attempts"]["items"]["properties"]
        expect_equal(set(row["kind"]["enum"]), set(attempts.KINDS))


@pytest.mark.parametrize(
    "rows", [None, [], [{"run": "r", "kind": "launch"}], [{"run": "", "kind": "launch"}], "x"]
)
def test_the_schema_and_the_attempts_reader_accept_the_same_rows(rows: JsonValue) -> None:
    entry: JsonObject = {"issue": 1, "outcome": "merged", "finished_at": NOW, "attempts": rows}
    try:
        attempts.count([entry], datetime.fromisoformat(NOW))
        readable = True
    except attempts.LedgerReadError:
        readable = False
    problems, _ = ds.check({**record_example(), "finished": [entry]})
    expect_equal(readable, not problems)


@pytest.mark.parametrize("name", list(record_example()))
def test_each_missing_section_is_a_problem_with_a_fix(name: str) -> None:
    state = record_example()
    del state[name]
    problems, _ = ds.check(state)
    expect_equal([row["path"] for row in problems], [name])
    expect_equal("last good record" in str(problems[0]["fix"]), name in ds.LIVE_LISTS)
    expect(problems[0]["fix"], "the problem has no fix")


@pytest.mark.parametrize("name", ds.LIVE_LISTS)
def test_an_empty_value_for_a_live_list_needs_the_last_good_record(name: str) -> None:
    problems, _ = ds.check({**record_example(), name: None})
    expect_equal([(row["path"], row["fix"]) for row in problems], [(name, ds.RESTORE)])


def test_a_wrong_type_and_a_bad_outcome_are_problems() -> None:
    state = {**record_example(), "cycle": "x", "finished": [{"issue": 1, "outcome": "done"}]}
    expect_equal([row["path"] for row in ds.check(state)[0]], ["cycle", "finished.0.outcome"])


def test_a_train_entry_must_be_an_object() -> None:
    state = {**record_example(), "merge_train": {"waiting": [None], "active": None}}
    expect_equal([row["path"] for row in ds.check(state)[0]], ["merge_train.waiting.0"])


def test_unknown_fields_and_old_workers_are_warnings() -> None:
    workers = [{"issue": 7597}, {"issue": 1, "config_version": A}]
    state = {**record_example(), "notes": "cycle 214", "active_workers": workers}
    problems, warnings = ds.check(state)
    expect_equal(problems, [])
    expect_equal([row["path"] for row in warnings], ["notes", "active_workers.0.config_version"])


def test_check_command_exit_codes(state_file: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(run(capsys, "check", "--state-file", state_file)[0], 0)
    state_file.write_text('{"cycle": 1}', encoding="utf-8")
    code, out, _ = run(capsys, "check", "--state-file", state_file)
    expect_equal((code, out["ok"]), (1, False))


@pytest.mark.parametrize("text", ["", "[]", "{", '{"a": NaN}', "```json\n[\n```"])
def test_an_unreadable_file_is_a_config_error(
    text: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_file.write_text(text, encoding="utf-8")
    code, out, _ = run(capsys, "check", "--state-file", state_file)
    expect_equal(code, 2)
    expect(str(state_file) in out["error"], repr(out["error"]))


def test_a_missing_or_binary_file_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(run(capsys, "check", "--state-file", tmp_path / "none.json")[0], 2)
    (tmp_path / "bin").write_bytes(b"\xff\xfe")
    expect_equal(run(capsys, "check", "--state-file", tmp_path / "bin")[0], 2)


# --- upgrade ----------------------------------------------------------------


def test_upgrade_adds_sections_once_and_keeps_a_backup(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = {
        **{k: v for k, v in record_example().items() if k not in {"merge_train", "config"}},
        "notes": "cycle 214",
        "finished": [{"issue": 1, "outcome": "merged"}],
    }
    state_file.write_text(json.dumps(old), encoding="utf-8")
    before = state_file.read_bytes()
    command = ("upgrade", "--state-file", state_file, "--history-checked")
    code, out, _ = run(capsys, *command)
    new = json.loads(state_file.read_text(encoding="utf-8"))
    expect_equal((code, out["added"]), (0, ["config", "merge_train"]))
    expect_equal(new, {**old, "config": None, "merge_train": {"waiting": [], "active": None}})
    backups = list(state_file.parent.glob("state.json.bak-*"))
    expect_equal([path.read_bytes() for path in backups], [before])
    expect(str(backups[0]) in out["restore"], repr(out["restore"]))
    expect_equal(run(capsys, *command)[1], {"added": [], "set_by_hand": [], "restore": None})
    expect_equal(list(state_file.parent.glob("state.json.bak-*")), backups)


def test_a_second_upgrade_never_replaces_a_backup(
    state_file: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ds, "utc_now", lambda: NOW)
    command = ("upgrade", "--state-file", state_file, "--history-checked")
    state_file.write_text('{"cycle": 1}', encoding="utf-8")
    state_file.chmod(0o600)
    expect_equal(run(capsys, *command)[0], 0)
    state_file.write_text('{"cycle": 2}', encoding="utf-8")
    expect_equal(run(capsys, *command)[0], 2)
    backup = next(state_file.parent.glob("state.json.bak-*"))
    expect_equal(backup.read_text(encoding="utf-8"), '{"cycle": 1}')
    expect_equal(backup.stat().st_mode, state_file.stat().st_mode)
    expect_equal(state_file.read_text(encoding="utf-8"), '{"cycle": 2}')


@pytest.mark.parametrize("name", ds.HISTORY_SECTIONS)
def test_upgrade_refuses_to_hide_history(
    name: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = record_example()
    del old[name]
    state_file.write_text(json.dumps(old), encoding="utf-8")
    before = state_file.read_bytes()
    code, out, _ = run(capsys, "upgrade", "--state-file", state_file)
    expect_equal(code, 1)
    expect(name in out["error"], repr(out["error"]))
    expect("--history-checked" in out["error"], repr(out["error"]))
    expect_equal(state_file.read_bytes(), before)


def test_upgrade_reports_what_a_person_must_set() -> None:
    state = record_example()
    names = ["mode", "active_workers", "finished", "cutover"]
    for name in names:
        del state[name]
    added, left = ds.upgrade(state, history_checked=True)
    expect_equal(added, [])
    expect_equal(sorted(left), sorted(names))


def test_upgrade_refuses_another_schema() -> None:
    with pytest.raises(LoopError, match="factory-dispatcher-state/v2"):
        ds.upgrade({"schema": "factory-dispatcher-state/v2"}, history_checked=True)


def test_upgrade_dry_run_writes_nothing(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_file.write_text("{}", encoding="utf-8")
    command = ("upgrade", "--state-file", state_file, "--history-checked", "--dry-run")
    added = run(capsys, *command)[1]["added"]
    expect("skipped" in added, repr(added))
    expect_equal(state_file.read_text(encoding="utf-8"), "{}")


def test_a_failed_write_is_reported(
    state_file: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: Path | str) -> None:
        raise OSError(28, "No space left on device")

    state_file.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ds, "atomic_write_text", full)
    code, out, _ = run(capsys, "upgrade", "--state-file", state_file, "--history-checked")
    expect_equal(code, 2)
    expect("No space left" in out["error"], repr(out["error"]))


def test_the_dispatcher_rules_pin_and_copy_the_config_version() -> None:
    """The commands do nothing if no step of the cycle names them."""
    rules = " ".join((DISPATCHER / "dispatcher.md").read_text(encoding="utf-8").split())
    steps = re.split(r" (?=\d+\. )", rules)
    first = next(step for step in steps if step.startswith("1. Read the state file"))
    expect("[pin the config version](state-record.md#config-version)" in first, repr(first))
    expect("at the pinned commit" in first, repr(first))
    reservation = next(step for step in steps if "to the reservation as" in step)
    expect("`config_version`" in reservation, repr(reservation))
    headings = (DISPATCHER / "state-record.md").read_text(encoding="utf-8").splitlines()
    expect("## Config version" in headings, repr(headings))
