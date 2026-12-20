"""The filing gate: friction schema v1 decides before the judge creates any issue."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import __main__ as judge_main
from scripts.friction_judge import abort, cycle
from scripts.friction_judge.filing_gate import (
    VALIDATOR_PATH,
    FilingGateError,
    check_body,
    required_labels,
    skill_fix_targets,
)
from scripts.friction_judge.findings import (
    Finding,
    FindingCountsError,
    key_marker,
    read_findings,
    write_findings,
)
from scripts.friction_judge.fix_target import HUB_ERROR_TARGET, TARGET_BY_CLASS
from tests.friction_judge.conftest import make_finding
from tests.friction_judge.fake_github import CONFIG, FakeGitHub, cycle_record
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from scripts.friction_judge.schema import CycleRecord

BAD_KEY = "actions:red:malformed"
NO_TOTAL_KEY = "hub:error:x"
NO_TOTAL_PROBLEM = "total_runs is 0"


def _malformed(key: str) -> Finding:
    # The root cause starts a line with a blocker, which the native-state rule refuses.
    finding = make_finding(key, ["malformed thing"])
    finding.root_cause = "Blocked by #12, which has to land first."
    return finding


def _plan(run_dir: Path, *last: Finding) -> None:
    found, meta = read_findings(run_dir / "findings.json")
    write_findings(run_dir / "findings.json", [*found, *last], meta)


def _file(gh: FakeGitHub, run_dir: Path, *, dry_run: bool = False) -> None:
    cycle.file_findings(CONFIG, gh, run_dir, dry_run=dry_run, duplicates={}, file_anyway=set())


def test_conforming_bodies_are_filed_with_the_friction_label(run_dir: Path) -> None:
    gh = FakeGitHub(search_hits={"possible dup": [9]})
    _file(gh, run_dir)
    expect_equal(len(gh.created), 2)
    expect(all(c["labels"] == ["friction"] for c in gh.created), "a body lost its label")
    for created in gh.created:
        result = check_body(created["body"])
        expect(result.valid, f"a filed body breaks schema v1: {result.errors}")


def test_a_malformed_body_creates_no_issue_even_after_valid_ones(run_dir: Path) -> None:
    _plan(run_dir, _malformed(BAD_KEY))
    gh = FakeGitHub()
    with pytest.raises(FilingGateError) as caught:
        _file(gh, run_dir)
    expect_equal(gh.created, [])
    expect_equal(list(caught.value.problems), [BAD_KEY])
    expect(
        any("native relationship" in e for e in caught.value.problems[BAD_KEY]),
        f"the error does not name the rule: {caught.value.problems}",
    )
    plan = json.loads((run_dir / "filing.json").read_text(encoding="utf-8"))
    expect_equal((plan["filed"], plan["complete"]), ({}, False))


def test_the_gate_names_every_failing_finding_at_once(run_dir: Path) -> None:
    _plan(run_dir, _malformed("actions:red:first"), _malformed("actions:red:second"))
    with pytest.raises(FilingGateError) as caught:
        _file(FakeGitHub(), run_dir)
    expect_equal(sorted(caught.value.problems), ["actions:red:first", "actions:red:second"])


def test_a_dry_run_is_gated_too(run_dir: Path) -> None:
    _plan(run_dir, _malformed(BAD_KEY))
    with pytest.raises(FilingGateError):
        _file(FakeGitHub(), run_dir, dry_run=True)


def test_a_malformed_finding_that_is_a_duplicate_does_not_block_the_cycle(run_dir: Path) -> None:
    _plan(run_dir, _malformed(BAD_KEY))
    marker = f"<!-- friction-key: {BAD_KEY} -->"
    gh = FakeGitHub({7: {"title": "t", "labels": ["friction"], "body": marker}})
    _file(gh, run_dir)
    expect_equal(len(gh.created), 3)
    expect(not any(BAD_KEY in c["body"] for c in gh.created), "the duplicate was filed again")


def test_the_cli_exits_1_and_names_each_key_and_error(
    run_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _plan(run_dir, _malformed(BAD_KEY))
    gh = FakeGitHub()
    monkeypatch.setattr(judge_main, "GitHub", lambda *_args, **_kwargs: gh)
    code = judge_main.main(["file", "--run-dir", str(run_dir)])
    expect_equal(code, 1)
    error = json.loads(capsys.readouterr().err)
    expect_equal(list(error["findings"]), [BAD_KEY])
    expect_equal(gh.created, [])


def test_the_cli_exits_1_for_a_finding_without_a_run_total(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(_args: argparse.Namespace) -> None:
        raise FindingCountsError(NO_TOTAL_KEY, NO_TOTAL_PROBLEM)

    monkeypatch.setattr(judge_main, "_dispatch", refuse)
    expect_equal(judge_main.main(["scan", "--run-dir", "unused"]), 1)
    expect("total_runs is 0" in capsys.readouterr().err, "the error lost its reason")


def test_the_validator_is_the_friction_skills_script() -> None:
    expect(VALIDATOR_PATH.is_file(), f"no validator at {VALIDATOR_PATH}")
    expect_equal(VALIDATOR_PATH.parts[-4:], ("skills", "friction", "scripts", "validate_issue.py"))


def test_every_mapped_fix_target_is_one_the_validator_lists() -> None:
    listed = set(skill_fix_targets())
    expect((set(TARGET_BY_CLASS.values()) | {HUB_ERROR_TARGET}) <= listed, "a target is unlisted")


def test_an_unmeasured_body_asks_for_the_unmeasured_label() -> None:
    unmeasured = (
        "Friction class: `agent-tool`. Source: `judge`.\nScan window: a to b.\n\n"
        "## Measured cost\n\n- cost: unmeasured\n- Reason: r\n- Closing measurement: m\n\n"
        "## Evidence\n\n- failed_runs: unmeasured\n- total_runs: unmeasured\n"
        "- failure_rate: unmeasured\n- link\n\n## Suspected root cause\n\nc\n\n"
        "## Fix target\n\ncodebase: x\n"
    )
    expect_equal(required_labels("friction", unmeasured), ["friction", "friction:unmeasured"])


def _aborted(check: str = "scan_under_friction") -> CycleRecord:
    return cycle_record(
        decision={
            "action": "abort",
            "cadence_minutes": 360,
            "reason": "no route to run records (actions: unavailable: boom, hub: unavailable: x)",
            "token_check": check,
        },
        sources={"hub": "unavailable: x", "actions": "unavailable: boom", "transcripts": "ok"},
        scan_tokens=None,
    )


@pytest.mark.parametrize(
    ("token_check", "target"),
    [
        ("scan_over_friction", "factory definition"),
        ("scan_under_friction", "environment and runner config"),
    ],
)
def test_the_abort_body_conforms_in_its_unmeasured_form(token_check: str, target: str) -> None:
    body = abort.abort_body(_aborted(token_check), 3)
    result = check_body(body)
    expect(result.valid, f"the abort body breaks schema v1: {result.errors}")
    expect_equal(result.labels, ["friction", "friction:unmeasured"])
    expect(f"## Fix target\n\n{target}:" in body, "the abort fix target is wrong")
    expect("Scan cost: unmeasured" in body, "the abort body lost the scan cost line")


@pytest.mark.parametrize(
    "hostile",
    [
        "boom\nBlocked by #5",
        "boom\r\nstate: blocked",
        "boom <!-- attempt 3 -->",
        "boom\n<!--\nstate: blocked\n-->",
    ],
)
def test_the_abort_body_conforms_when_a_reason_or_state_is_hostile(hostile: str) -> None:
    record = _aborted()
    record["decision"]["reason"] = hostile
    record["sources"]["hub"] = hostile
    body = abort.abort_body(record, 3)
    result = check_body(body)
    expect(result.valid, f"a hostile reason or source state broke the abort body: {result.errors}")
    expect("<!--" not in body.replace(key_marker(abort.ABORT_KEY), ""), "a comment opener leaked")
    expect(
        all(not line.startswith("Blocked by") for line in body.splitlines()),
        "a state line starts like a recorded blocker",
    )


def test_a_broken_abort_body_creates_no_abort_issue(
    run_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(abort, "abort_body", lambda *_a: "not schema v1\n")
    gh = FakeGitHub()
    with pytest.raises(FilingGateError):
        abort.file_abort(CONFIG, gh, run_dir, _aborted(), 3)
    expect_equal(gh.created, [])
