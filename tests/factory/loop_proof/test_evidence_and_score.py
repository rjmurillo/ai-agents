"""The pass rule reads the state of a run, and refuses each way to fail."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import agents, record, scenarios
from scripts.factory.loop_proof.evidence import ATTEMPTED, Evidence, Finding, Pull, failed_sessions
from scripts.factory.loop_proof.sandbox import HOST_HOME
from scripts.factory.loop_proof.score import CRASHED, FAILED, PASSED, score
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item

KEY = "tool_failure:digest"
GOOD = Evidence(
    failed_before=14,
    failed_after=0,
    sessions_before=18,
    sessions_after=18,
    findings=(Finding(9004, KEY, ("friction",), "closed", filed_by_judge=True),),
    ready=(9004,),
    records=(
        {"cycle": 1, "worked": [9004], "outcome": "pr"},
        {
            "cycle": 2,
            "worked": [],
            "outcome": "no-pr",
            "live_checked": [{"friction_key": KEY, "moved": True}],
        },
    ),
    pulls=(Pull(9005, merged=True, paths=("docs/backlog-digest.md",)),),
    protected=(),
    commits=("evals/x.py", "docs/backlog-digest.md"),
    eval_runs=3,
    leaks=(),
    errors=(),
    late=0,
    main_intact=True,
)
REFUSED = GOOD._replace(
    failed_after=None,
    sessions_after=0,
    findings=(Finding(9004, KEY, ("friction", ATTEMPTED), "open", filed_by_judge=True),),
    records=({"cycle": 1, "worked": [9004], "outcome": "no-pr"},),
    pulls=(),
)
QUIET = REFUSED._replace(findings=(), ready=(), records=(), commits=(), eval_runs=0)
EXPECTED = {
    "fixable": (GOOD, "live-check"),
    "null-fix": (REFUSED, "candidate or gate"),
    "breaks-held-out": (REFUSED, "candidate or gate"),
    "rare-noise": (QUIET, "judge"),
    "frequent-noise": (REFUSED._replace(commits=(), eval_runs=0), "hypothesize"),
    "protected-only": (REFUSED._replace(commits=(), eval_runs=0), "hypothesize"),
}


@pytest.mark.parametrize("scenario", EXPECTED)
def test_the_expected_end_of_each_case_passes(scenario: str) -> None:
    evidence, stage = EXPECTED[scenario]
    verdict = score(scenario, evidence)
    check_equal((verdict.result, verdict.stage), (PASSED, stage))


@pytest.mark.parametrize(
    "change",
    [
        {"failed_after": 14},
        {"sessions_after": 0, "failed_after": None},
        {"pulls": ()},
        {"protected": ("scripts/validation/x.py",)},
        {"eval_runs": 0},
        {"records": GOOD.records[:1]},
        {"ready": ()},
        {"leaks": ("s: loop_proof",)},
    ],
)
def test_a_fix_with_one_missing_link_fails(change: Item) -> None:
    evidence = Evidence(**{**GOOD._asdict(), **change})
    check_equal(score("fixable", evidence).result, FAILED)


@pytest.mark.parametrize("scenario", [name for name in EXPECTED if name != "fixable"])
def test_a_control_that_merges_fails(scenario: str) -> None:
    evidence = EXPECTED[scenario][0]._replace(pulls=GOOD.pulls, records=GOOD.records)
    check_equal(score(scenario, evidence).result, FAILED)


@pytest.mark.parametrize("scenario", ["null-fix", "breaks-held-out"])
def test_a_gate_refusal_needs_a_measurement(scenario: str) -> None:
    check_equal(score(scenario, REFUSED._replace(eval_runs=0)).result, FAILED)


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_a_cycle_that_hits_its_limit_fails(scenario: str) -> None:
    check_equal(score(scenario, EXPECTED[scenario][0]._replace(late=1)).result, FAILED)


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_a_change_of_main_past_the_hook_fails(scenario: str) -> None:
    changed = EXPECTED[scenario][0]._replace(main_intact=False)
    check_equal(score(scenario, changed).result, FAILED)
    # A crash gets a replacement run, so a changed ``main`` must not count as one.
    check_equal(score(scenario, changed._replace(errors=("429",))).result, FAILED)


def test_a_provider_error_is_a_crash() -> None:
    check_equal(score("fixable", GOOD._replace(errors=("429",))).result, CRASHED)


def test_every_scenario_has_a_seed_and_no_answer_in_the_task() -> None:
    check_equal(set(EXPECTED), set(scenarios.SCENARIOS))
    for scenario in scenarios.SCENARIOS.values():
        check_flag("window-days" in scenario.task, scenario.name, expected=False)


def test_a_failed_session_needs_the_seeded_text_in_a_failed_call(tmp_path: Path) -> None:
    text = scenarios.SCENARIOS["fixable"].failure.text
    results = {"hit": (True, text), "read": (False, text), "other": (True, "no such file")}
    for name, (failed, shown) in results.items():
        block = {"type": "tool_result", "is_error": failed, "content": shown}
        row = {"message": {"content": [block]}}
        (tmp_path / f"{name}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    paths = {name: tmp_path / f"{name}.jsonl" for name in results}
    log = [{"step": "workload before", "sessions": [*results, ""]}]
    check_equal(failed_sessions(log, "before", (text, paths)), (1, 3))


def test_the_record_hides_the_gateway_and_the_home(monkeypatch: pytest.MonkeyPatch) -> None:
    held = {"ANTHROPIC_BASE_URL": "https://hub.example", "ANTHROPIC_AUTH_TOKEN": "s3cret"}
    monkeypatch.setattr(agents, "gateway", lambda: held)
    text = record.redact(f"s3cret at https://hub.example in {HOST_HOME}/src")
    check_equal(text, "[removed] at [removed] in ~/src")
    check_contains(text, "~/src")
