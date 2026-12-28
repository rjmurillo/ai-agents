"""The judge and the factory loop share one list of cost units: the blueprint's ``cost_units``."""

from __future__ import annotations

import ast
import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_queue import missing_fields, parse_finding
from scripts.friction_judge import __main__ as judge_cli
from scripts.friction_judge import findings, scorers
from scripts.friction_judge.findings import Cost, issue_body
from scripts.friction_judge.github_io import REPO_ROOT
from tests.factory.factory_helpers import JUDGE
from tests.friction_judge.conftest import make_finding
from tests.friction_judge.test_scorers import SAMPLES, SCORER, _verdict
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.findings import Finding

WINDOW = ("2026-12-11T00:00:00Z", "2026-12-18T00:00:00Z")
EVENTS = 3
SAMPLE_TOKENS = 10
ATTEMPT_WASTE = {
    "rework": "rework_events",
    "iteration_cycles": "iteration_cycles_events",
    "failed_tool_calls": "failed_tool_calls_events",
}
OTHER_WASTE = sorted(set(scorers.WASTE_CLASSES) - set(ATTEMPT_WASTE))


def _scored(*wastes: str) -> Finding:
    # One failing session per waste source, all with one incident key.
    verdicts = [
        _verdict(session, 0.4, waste_source=waste, count=EVENTS)
        for session, waste in zip("abc", wastes, strict=False)
    ]
    [finding] = scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)
    return finding


@pytest.mark.parametrize("waste", sorted(scorers.WASTE_CLASSES))
def test_the_loop_reads_the_cost_of_every_waste_source(waste: str) -> None:
    parsed = parse_finding(issue_body(_scored(waste), WINDOW), JUDGE)
    expect_equal(missing_fields(parsed, JUDGE), [])
    expect_equal(parsed.problems, [])


@pytest.mark.parametrize(("waste", "unit"), sorted(ATTEMPT_WASTE.items()))
def test_repeated_attempts_are_filed_as_events(waste: str, unit: str) -> None:
    finding = _scored(waste, waste)
    expect_equal(finding.cost, Cost(unit=unit, value=2 * EVENTS))
    expect_equal(parse_finding(issue_body(finding, WINDOW), JUDGE).cost, {"retries": 2 * EVENTS})


@pytest.mark.parametrize("waste", OTHER_WASTE)
def test_events_that_are_not_attempts_are_filed_as_session_tokens(waste: str) -> None:
    finding = _scored(waste, waste)
    expect_equal(finding.cost, Cost(unit="session_tokens", value=2 * SAMPLE_TOKENS))
    expect_equal(finding.counts["waste_events"], 2 * EVENTS)
    parsed = parse_finding(issue_body(finding, WINDOW), JUDGE)
    expect_equal(parsed.cost, {"tokens": 2 * SAMPLE_TOKENS})


def test_two_kinds_of_attempt_in_one_incident_add_up_as_retries() -> None:
    finding = _scored("rework", "iteration_cycles")
    expect_equal(finding.cost, Cost(unit="retries", value=2 * EVENTS))


def test_a_failed_call_mixed_with_a_repeat_is_not_filed_as_a_retry() -> None:
    finding = _scored("failed_tool_calls", "rework")
    expect_equal(finding.cost, Cost(unit="session_tokens", value=2 * SAMPLE_TOKENS))
    expect_equal(finding.counts["waste_events"], 2 * EVENTS)


def test_an_attempt_and_another_waste_source_are_filed_as_session_tokens() -> None:
    finding = _scored("rework", "stage_overhead")
    expect_equal(finding.cost, Cost(unit="session_tokens", value=2 * SAMPLE_TOKENS))


def test_a_session_with_two_verdicts_counts_its_tokens_once() -> None:
    verdicts = [_verdict("a", 0.4, waste_source="stage_overhead") for _ in range(2)]
    [finding] = scorers.findings_from_verdicts(verdicts, SCORER, SAMPLES)
    expect_equal(finding.cost.value, SAMPLE_TOKENS)
    expect_equal(finding.counts["session_tokens"], SAMPLE_TOKENS)


def _cost_units(path: Path) -> list[str]:
    """Return the unit of each ``Cost(...)`` call in a file, or its source when it is not a literal.

    Returns:
        One text per call.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Cost"
    ]
    units = [
        next((k.value for k in call.keywords if k.arg == "unit"), None)
        or next(iter(call.args), None)
        for call in calls
    ]
    return [
        str(unit.value) if isinstance(unit, ast.Constant) else ast.unparse(unit)
        for unit in units
        if unit is not None
    ]


def test_the_loop_knows_every_unit_written_in_the_judge() -> None:
    folder = REPO_ROOT / "scripts" / "friction_judge"
    found = {unit for path in sorted(folder.glob("*.py")) for unit in _cost_units(path)}
    # The one computed unit. The waste source tests above cover each of its values.
    unknown = found - set(JUDGE["cost_units"]) - {"EVENT_UNITS[lead['waste_source']]"}
    expect_equal(unknown, set())
    expect("failed_requests" in found, "the scan found no unit")


def test_a_finding_with_a_unit_the_loop_does_not_know_is_refused() -> None:
    fields = make_finding("k:unit", []).to_dict()
    fields["cost"]["unit"] = "mystery_events"
    with pytest.raises(ValueError, match="the factory loop does not know cost unit"):
        findings.Finding.from_dict(fields)


def _write_session(path: Path, *stamps: str, **extra: str) -> None:
    # Each stamp is one assistant message that costs SAMPLE_TOKENS.
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "type": "assistant",
            "timestamp": stamp,
            "message": {"id": f"{path.stem}-{stamp}", "usage": {"input_tokens": SAMPLE_TOKENS}},
            **extra,
        }
        for stamp in stamps
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_sampled_tokens_cover_the_window_and_the_subagents(tmp_path: Path) -> None:
    session = tmp_path / "s.jsonl"
    before, inside, after = "2026-12-10T00:00:00Z", "2026-12-12T00:00:00Z", WINDOW[1]
    _write_session(session, before, inside, after)
    subagent = tmp_path / "s" / "subagents" / "agent-1.jsonl"
    _write_session(subagent, inside, "2026-12-12T01:00:00Z", "2026-12-12T02:00:00Z", after)
    [row] = scorers.write_samples([(session, "random")], tmp_path, *WINDOW, SCORER)
    expect_equal(row["session_tokens"], 4 * SAMPLE_TOKENS)


def test_a_session_with_no_measured_tokens_is_not_sampled(tmp_path: Path) -> None:
    session = tmp_path / "s.jsonl"
    _write_session(session, "2026-12-10T00:00:00Z")
    expect_equal(scorers.write_samples([(session, "random")], tmp_path, *WINDOW, SCORER), [])
    expect_equal(list(tmp_path.glob("*.txt")), [])


def test_history_that_a_resumed_session_repeats_is_not_measured_again(tmp_path: Path) -> None:
    session = tmp_path / "s.jsonl"
    _write_session(session, "2026-12-12T00:00:00Z", forkedFrom="source")
    copied = session.read_text(encoding="utf-8")
    expect_equal(scorers.write_samples([(session, "random")], tmp_path, *WINDOW, SCORER), [])
    _write_session(session, "2026-12-13T00:00:00Z")
    session.write_text(copied + session.read_text(encoding="utf-8"), encoding="utf-8")
    [row] = scorers.write_samples([(session, "random")], tmp_path, *WINDOW, SCORER)
    expect_equal(row["session_tokens"], SAMPLE_TOKENS)
    expect_equal(row["first_seen"], "2026-12-13T00:00:00Z")


def test_a_session_with_no_first_record_does_not_hide_the_start_of_the_incident() -> None:
    verdicts = [_verdict(session, 0.4) for session in "ab"]
    samples = {"a": SAMPLES["a"] | {"first_seen": "", "last_seen": ""}, "b": SAMPLES["b"]}
    [finding] = scorers.findings_from_verdicts(verdicts, SCORER, samples)
    expect_equal(finding.first_seen, SAMPLES["b"]["first_seen"])
    [alone] = scorers.findings_from_verdicts(verdicts[:1], SCORER, samples)
    expect_equal((alone.first_seen, alone.last_seen), ("unknown", "unknown"))


def test_the_cli_names_what_is_wrong_with_the_blueprint(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    run_dir: Path,
) -> None:
    blueprint = tmp_path / "blueprint.yaml"
    blueprint.write_text("config: {}\n", encoding="utf-8")
    monkeypatch.setattr(findings, "DEFAULT_BLUEPRINT", blueprint)
    findings.loop_cost_units.cache_clear()
    try:
        code = judge_cli.main(["file", "--run-dir", str(run_dir), "--dry-run"])
    finally:
        findings.loop_cost_units.cache_clear()
    expect_equal(code, 2)
    error = json.loads(capsys.readouterr().err)
    expect_equal(error["error"], "the blueprint is invalid")
    expect(bool(error["details"]), "the error has no details")


def test_a_findings_file_with_an_unknown_unit_exits_1_and_says_what_to_do(
    capsys: pytest.CaptureFixture[str], run_dir: Path
) -> None:
    path = run_dir / "findings.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    first = payload["findings"][0]
    first["cost"]["unit"] = "mystery_events"
    path.write_text(json.dumps(payload), encoding="utf-8")
    expect_equal(judge_cli.main(["file", "--run-dir", str(run_dir), "--dry-run"]), 1)
    error = capsys.readouterr().err
    expect("mystery_events" in error, "the error names no unit")
    expect("run scan again in a new run directory" in error, "the error names no way out")
