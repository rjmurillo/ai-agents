"""Review round four: config bounds, parsers, ledger selection, claim lease, paths, writer."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, NoReturn, cast

import pytest
import yaml

from scripts.ci import merge_tree_materialization as mtm
from scripts.factory import improvement_loop as cli
from scripts.factory import (
    loop_config,
    loop_ledger,
    loop_paths,
    loop_queue,
    loop_remote,
    loop_streak,
)
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    load_json_strict,
)
from scripts.factory.loop_ledger import Claim, LedgerRead
from tests.factory import judge_fixtures
from tests.factory.factory_helpers import (
    CONFIG,
    JUDGE,
    FakeGitHub,
    check_contains,
    check_equal,
    check_flag,
    claim_comment,
    fenced,
    git,
    pr_record,
    record,
)
from tests.factory.paths_helpers import commit, feature, init_repo, run_check_paths, write

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

CADENCE = CONFIG["cadence_minutes"]
T0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _blueprint(directory: Path) -> JsonObject:
    text = (directory / "blueprint.yaml").read_text(encoding="utf-8")
    return cast("JsonObject", yaml.safe_load(text))


def _save(directory: Path, data: JsonObject) -> Path:
    path = directory / "blueprint.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _types(data: JsonObject) -> dict[str, dict[str, str]]:
    return cast("dict[str, dict[str, str]]", data["types"])


# Item 4: the scoreboard window in the blueprint has the calendar bound of --days.


def test_a_scoreboard_window_beyond_the_calendar_is_a_config_error(
    blueprint_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _blueprint(blueprint_dir)
    cast("JsonObject", data["config"])["scoreboard_window_days"] = 999999999999
    path = _save(blueprint_dir, data)
    check_contains("\n".join(loop_config.blueprint_errors(data, blueprint_dir)), "calendar date")
    check_equal(cli.main(["validate", "--blueprint", str(path)]), EXIT_LOGIC, "validate")
    capsys.readouterr()
    check_equal(cli.main(["scoreboard", "--blueprint", str(path)]), EXIT_CONFIG, "scoreboard")


def test_a_scoreboard_window_inside_the_calendar_is_valid(blueprint_dir: Path) -> None:
    data = _blueprint(blueprint_dir)
    cast("JsonObject", data["config"])["scoreboard_window_days"] = 3650
    check_equal(loop_config.blueprint_errors(data, blueprint_dir), [], "errors")


# Item 5: cyclic type references.


@pytest.mark.parametrize(
    "expr", ["CycleRecord?", "CycleRecord", "list[CycleRecord]", "dict[str, CycleRecord]"]
)
def test_a_type_that_refers_to_itself_is_rejected(blueprint_dir: Path, expr: str) -> None:
    data = _blueprint(blueprint_dir)
    _types(data)["CycleRecord"]["child"] = expr
    errors = "\n".join(loop_config.blueprint_errors(data, blueprint_dir))
    check_contains(errors, "'CycleRecord' refers to itself")


def test_two_types_that_refer_to_each_other_are_rejected(blueprint_dir: Path) -> None:
    data = _blueprint(blueprint_dir)
    types = _types(data)
    types["Left"] = {"right": "Right?"}
    types["Right"] = {"left": "list[Left]"}
    errors = "\n".join(loop_config.blueprint_errors(data, blueprint_dir))
    check_contains(errors, "'Left' refers to itself", "'Right' refers to itself")


def test_an_acyclic_named_reference_stays_valid(blueprint_dir: Path) -> None:
    data = _blueprint(blueprint_dir)
    types = _types(data)
    types["Outer"] = {"inner": "Finding", "many": "list[Finding]", "maybe": "Finding?"}
    check_equal(loop_config.blueprint_errors(data, blueprint_dir), [], "errors")


# Item 6: a known cost unit with a bad value makes the finding unparsed.


def _judge_body(line: str) -> str:
    return judge_fixtures.TOOL_FAILURE.replace("- 11 failed_tool_calls", line, 1)


@pytest.mark.parametrize("value", ["-2", "1e3", "12abc", "1.2.3", "--"])
def test_a_known_unit_with_a_bad_value_is_unparsed(value: str) -> None:
    finding = loop_queue.parse_finding(_judge_body(f"- {value} failed_tool_calls"), JUDGE)
    check_flag(bool(finding.problems), "problems", expected=True)
    check_equal(loop_queue.classify_finding(finding, [], CONFIG), "unparsed", "status")


def test_an_unknown_unit_with_a_number_stays_a_note() -> None:
    finding = loop_queue.parse_finding(
        _judge_body("- 4 mystery_unit\n- 11 failed_tool_calls"), JUDGE
    )
    check_equal(finding.problems, ["unknown cost unit 'mystery_unit'"], "notes")
    check_equal(loop_queue.classify_finding(finding, [], CONFIG), "ready", "status")


# Item 7: prose counts take the whole value token.


@pytest.mark.parametrize(
    "line", ["Failed runs: 10.5", "failed runs: 10.5.", "Tokens: 1.5", "Retries: 2.5"]
)
def test_a_prose_count_with_a_fraction_is_unparsed(line: str) -> None:
    body = f"{line}\nFailed runs: 12\nTokens: 1000\nRetries: 1\n"
    key = line.split(":", maxsplit=1)[0].lower()
    only = (
        f"{line}\nWall minutes: 5\n" if key.startswith("failed") else f"Failed runs: 12\n{line}\n"
    )
    finding = loop_queue.parse_finding(only, JUDGE)
    check_flag(bool(finding.problems), f"problems for {body!r}", expected=True)
    check_equal(loop_queue.classify_finding(finding, [], CONFIG), "unparsed", "status")


def test_comma_grouped_counts_and_a_sentence_period_still_parse() -> None:
    finding = loop_queue.parse_finding(
        "Failed runs: 1,200.\nTokens: 2,500,000.\nWall minutes: 3.5.\nRetries: 4\n", JUDGE
    )
    check_equal(finding.failed_runs, 1200, "failed_runs")
    check_equal(finding.cost, {"tokens": 2500000.0, "wall_minutes": 3.5, "retries": 4.0}, "cost")


# Item 8: deep nesting is a ValueError, not a crash.


def test_deeply_nested_json_is_a_value_error() -> None:
    # The depth at which the decoder recurses out depends on the C stack size,
    # so the real input accepts either decoder message.
    with pytest.raises(ValueError, match=r"nested too deeply|Expecting value"):
        load_json_strict("[" * 100000)


def test_a_recursion_error_maps_to_a_nesting_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def recurse_out(_text: str, **_hooks: Callable[[str], float]) -> NoReturn:
        raise RecursionError

    monkeypatch.setattr(json, "loads", recurse_out)
    with pytest.raises(ValueError, match="nested too deeply"):
        load_json_strict("[]")


def test_a_deeply_nested_fence_does_not_crash_the_parser() -> None:
    body = "```friction-finding\n" + "[" * 100000 + "\n```\n"
    check_equal(loop_queue.parse_finding(body, JUDGE).failed_runs, None, "failed_runs")


# Item 9: a fence that does not validate yields to usable prose.

PROSE = "Failed runs: 12\nTokens: 1000\n"


def test_an_invalid_fence_yields_to_valid_prose() -> None:
    body = fenced(failed_runs="many") + PROSE
    finding = loop_queue.parse_finding(body, JUDGE)
    check_equal([finding.source, finding.failed_runs, finding.problems], ["prose", 12, []], "found")


def test_a_valid_fence_wins_over_prose() -> None:
    finding = loop_queue.parse_finding(fenced() + "Failed runs: 99\nTokens: 5\n", JUDGE)
    check_equal([finding.source, finding.failed_runs], ["fenced", 12], "found")


def test_an_invalid_fence_with_no_usable_prose_keeps_its_diagnostics() -> None:
    finding = loop_queue.parse_finding(fenced(failed_runs="many") + "Failed runs: 3\n", JUDGE)
    check_equal(finding.source, "fenced", "source")
    check_flag(bool(finding.problems), "diagnostics", expected=True)


REJECTED_FENCE = (
    "```friction-finding\n"
    '{"failed_runs": 12, "cost": {"retries": -1}, '
    '"suspected_root_cause": "Failed runs: 20. Tokens: 1000."}\n'
    "```\n"
)


def test_prose_inside_an_invalid_fence_is_never_read() -> None:
    finding = loop_queue.parse_finding(REJECTED_FENCE, JUDGE)
    check_equal([finding.source, finding.failed_runs], ["fenced", None], "fence stays")
    check_flag(bool(finding.problems), "diagnostics", expected=True)


def test_prose_outside_an_invalid_fence_is_still_read() -> None:
    finding = loop_queue.parse_finding(REJECTED_FENCE + PROSE, JUDGE)
    check_equal([finding.source, finding.failed_runs, finding.problems], ["prose", 12, []], "prose")


def test_prose_inside_a_fence_with_broken_json_is_never_read() -> None:
    body = '```friction-finding\n{"suspected_root_cause": "Failed runs: 20. Tokens: 1000."\n```\n'
    check_equal(loop_queue.parse_finding(body, JUDGE).failed_runs, None, "failed_runs")


# Item 11: the claim lease is judged when the run confirms.


def _clock(monkeypatch: pytest.MonkeyPatch, *times: datetime) -> None:
    ticks = iter(times)
    monkeypatch.setattr(loop_ledger, "utc_now", lambda: next(ticks))


def test_a_claim_that_expired_before_confirmation_loses_to_a_rival(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    confirm = T0 + timedelta(minutes=3 * CADENCE)
    rival = claim_comment((confirm - timedelta(minutes=1)).isoformat(), 90)
    fake = FakeGitHub(monkeypatch, [])
    fake.rival_after_post = rival
    _clock(monkeypatch, T0, confirm)
    check_equal(cli.main(["claim"]), EXIT_LOGIC, "exit code")


def test_a_claim_confirmed_within_its_lease_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    rival = claim_comment((T0 + timedelta(seconds=30)).isoformat(), 90)
    fake = FakeGitHub(monkeypatch, [])
    fake.rival_after_post = rival
    _clock(monkeypatch, T0, T0 + timedelta(minutes=1))
    check_equal(cli.main(["claim"]), EXIT_OK, "exit code")


# Item 12: a staged edit counts even when the working copy matches HEAD again.


def test_a_staged_edit_to_a_protected_file_is_an_offender(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    write(tmp_path, "scripts/factory/guard.py", "safe")
    commit(tmp_path, "add guard")
    feature(tmp_path)
    write(tmp_path, "evals/new.yaml")
    base = commit(tmp_path, "add an eval")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    write(tmp_path, "scripts/factory/guard.py", "weakened")
    git(tmp_path, "add", "scripts/factory/guard.py")
    write(tmp_path, "scripts/factory/guard.py", "safe")
    code, out = run_check_paths(capsys, monkeypatch, tmp_path, base)
    paths = [item["path"] for item in cast("list[JsonObject]", out["offending"])]
    check_equal([code, paths], [EXIT_LOGIC, ["scripts/factory/guard.py"]], "result")


def test_branch_changes_lists_a_staged_path(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write(tmp_path, "keep.txt", "staged")
    git(tmp_path, "add", "keep.txt")
    write(tmp_path, "keep.txt", "a")
    tree = git(tmp_path, "rev-parse", "HEAD^{tree}")
    check_equal(loop_paths.branch_changes(tree, tree, tmp_path), ["keep.txt"], "paths")


# Item 13: the writer applies the schemas the reader uses.


def _append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, rec: Json
) -> tuple[int, list[tuple[int, str]]]:
    fake = FakeGitHub(monkeypatch, [])
    path = tmp_path / "record.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    return cli.main(["ledger", "--append", str(path)]), fake.posted


def test_a_shipped_entry_with_an_empty_pr_is_refused_before_posting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rec = pr_record(1)
    rec["shipped"][0]["pr"] = ""
    code, posted = _append(monkeypatch, tmp_path, cast("Json", rec))
    check_equal([code, posted], [EXIT_LOGIC, []], "result")
    check_contains(capsys.readouterr().out, "shipped.0")


def test_a_live_checked_entry_with_an_empty_pr_is_refused_before_posting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rec = record(1, "no-pr")
    rec["live_checked"] = [{"friction_key": "k", "pr": "", "post_count": 0, "moved": True}]
    code, posted = _append(monkeypatch, tmp_path, cast("Json", rec))
    check_equal([code, posted], [EXIT_LOGIC, []], "result")


def test_a_well_formed_entry_is_still_accepted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    code, posted = _append(monkeypatch, tmp_path, cast("Json", pr_record(1)))
    check_equal([code, len(posted)], [EXIT_OK, 1], "result")


# Item 14: an orphaned claim after an aborted record leaves abort set.


def test_an_orphaned_claim_after_an_aborted_record_keeps_abort() -> None:
    aborted = record(1, "aborted")
    claim = Claim(T0 - timedelta(minutes=10 * CADENCE), 1, 101)
    read = LedgerRead(
        records=[aborted],
        last_record_position=0,
        claims=[claim],
        unreadable=[],
        untrusted=[],
        record_positions=(0,),
    )
    orphans = loop_streak.orphaned_claims(read, T0, CADENCE)
    state = loop_streak.summarize_ledger(read.records, 5, orphans)
    check_equal([len(orphans), state["abort"]], [1, True], "orphans and abort")


# Item 16: ls-remote reads UTF-8 and replaces what it cannot decode.


def test_ls_remote_reads_utf8_and_replaces_bad_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Json] = {}

    def fake_run(command: list[str], **kwargs: Json) -> mtm.subprocess.CompletedProcess[str]:
        seen.update(kwargs)
        return mtm.subprocess.CompletedProcess(command, 0, f"{'a' * 40}\trefs/heads/main\n", "")

    monkeypatch.setattr(mtm.subprocess, "run", fake_run)
    loop_remote.remote_main_sha(tmp_path)
    check_equal([seen["encoding"], seen["errors"]], ["utf-8", "replace"], "kwargs")
